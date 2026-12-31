package impact

import (
	"fmt"
	"slices"
	"strings"

	"bloodhound/internal/message"
)

// A branch tracks its own ancestors so a diamond retains both incoming paths.
type key struct{ op, version, direction, field string }
type branch struct {
	key
	change    int
	hops      []Hop
	ancestors []key
	uncertain bool
}
type groupKey struct{ operation, version, group string }
type group struct {
	key  groupKey
	uses map[int][]Hop
}
type traversal struct {
	result     Result
	operations map[string][]*Operation
	edges      map[string][]*Edge
	groups     []*group
	index      map[groupKey]*group
	refs       map[Evidence]string
	changes    []Change
	stopped    bool
	remaining  int
}

func Analyze(cat Catalog, req Request) (Result, error) {
	if err := req.validate(); err != nil {
		return Result{}, err
	}
	t := traversal{
		operations: make(map[string][]*Operation, len(cat.Operations)), edges: map[string][]*Edge{},
		index: map[groupKey]*group{}, refs: map[Evidence]string{}, changes: req.Changes,
		result:    Result{Paths: []Path{}, Evidence: []Evidence{}, List: message.NewList()},
		remaining: 100000,
	}
	t.result.Join(cat.List)
	var root Operation
	// Keep the authorized catalog read-only. Only the per-branch match lists
	// may be compacted by applicable.
	for i := range cat.Operations {
		o := &cat.Operations[i]
		t.operations[o.ID] = append(t.operations[o.ID], o)
		if o.ID == req.Operation && o.Version == req.Version && o.Protocol != "ui" {
			root = *o
		}
	}
	if root.ID == "" {
		return Result{}, operationUnavailable
	}
	for i := range cat.Edges {
		e := &cat.Edges[i]
		t.edges[e.From] = append(t.edges[e.From], e)
	}
	for i, ch := range req.Changes {
		s := branch{key: key{root.ID, root.Version, ch.Direction, ch.Field}, change: i,
			hops: []Hop{hop(root, ch.Field, useOrigin, "")}}
		// A proposed addition cannot occur in the old schema. Start at the parent operation.
		if ch.Kind != "add" && ch.Kind != "retire" && !slices.ContainsFunc(root.Fields, func(f Field) bool {
			return f.Direction == ch.Direction && f.Path == ch.Field
		}) {
			s.uncertain = true
			t.add(newPath(decision{"unknown", fieldNotInContract, none}, []int{i}, s.hops))
		}
		t.walk(s)
	}
	t.combine()
	t.result.count()
	return t.result, nil
}

func hop(op Operation, field string, use message.Message, ref string) Hop {
	return Hop{Service: op.Service, Operation: op.Name, Version: op.Version, Field: field, Use: use.Error(), UseCode: use.Code,
		EvidenceID: ref, id: op.ID, protocol: op.Protocol}
}

func newPath(d decision, changes []int, hops []Hop) Path {
	return Path{Status: d.status, Reason: d.reason.Error(), ReasonCode: d.reason.Code, ReasonParams: d.reason.Params,
		Risk: d.risk.Error(), RiskCode: d.risk.Code, RiskParams: d.risk.Params, Changes: changes, Hops: hops}
}

func (t *traversal) reference(o Operation, e Edge) string {
	if e.File == "" || (e.Line <= 0 && e.Symbol == "") {
		return ""
	}
	ref := Evidence{Service: o.Service, Version: o.Version, Source: e.Source}
	if id, ok := t.refs[ref]; ok {
		return id
	}
	id := fmt.Sprintf("e%d", len(t.refs)+1)
	t.refs[ref] = id
	ref.ID = id
	t.result.Evidence = append(t.result.Evidence, ref)
	return id
}

func (t *traversal) limit() {
	if !t.stopped {
		t.result.Add(queryLimit)
	}
	t.stopped = true
}
func (t *traversal) add(p Path) {
	if len(t.result.Paths) >= 1000 {
		t.limit()
		return
	}
	t.result.Paths = append(t.result.Paths, p)
}
func (t *traversal) walk(s branch) {
	if t.stopped {
		return
	}
	var reason message.Message
	if slices.Contains(s.ancestors, s.key) {
		reason = callCycle
	}
	if len(s.ancestors) >= 16 {
		reason = hopLimit
	}
	if reason.Code != "" {
		t.add(newPath(decision{"unknown", reason, none}, []int{s.change}, s.hops))
		return
	}
	s.ancestors = append(s.ancestors, s.key)
	for _, consumer := range t.consumers(s) {
		if t.stopped {
			return
		}
		t.visit(s, consumer)
	}
}

type consumerKey struct{ id, version string }
type consumer struct {
	consumerKey
	matches []*Edge
}

// Preserve first-seen order, including consumers without a matching field.
func (t *traversal) consumers(s branch) []consumer {
	var ordered []consumer
	positions := map[consumerKey]int{}
	retired := t.changes[s.change].Kind == "retire"
	for _, e := range t.edges[s.op] {
		if t.remaining == 0 {
			t.limit()
			return nil
		}
		t.remaining--
		if e.Upstream != "" && e.Upstream != s.version {
			continue
		}
		key := consumerKey{e.To, e.Version}
		i, ok := positions[key]
		if !ok {
			i = len(ordered)
			positions[key] = i
			ordered = append(ordered, consumer{consumerKey: key})
		}
		if retired || s.matches(e) {
			ordered[i].matches = append(ordered[i].matches, e)
		}
	}
	if len(ordered) == 0 && len(s.hops) == 1 {
		t.add(newPath(decision{"unknown", noConsumer, none}, []int{s.change}, s.hops))
	}
	return ordered
}

func (s branch) matches(e *Edge) bool {
	if e.Direction != "*" && e.Direction != s.direction {
		return false
	}
	return e.Field == "*" || e.Field == s.field ||
		((e.Use == "forward" || e.Use == "derive") && strings.HasPrefix(s.field, e.Field+"."))
}

func (t *traversal) visit(s branch, c consumer) {
	found := false
	edges := applicable(c.matches, t.changes[s.change])
	for _, op := range t.operations[c.id] {
		if op.Version != c.version {
			continue
		}
		found = true
		if len(edges) == 0 {
			t.follow(s, *op, Edge{Use: "unknown"})
		}
		for _, e := range edges {
			if t.stopped {
				return
			}
			t.follow(s, *op, *e)
		}
	}
	if !found {
		t.add(newPath(decision{"unknown", consumerVersionMissing, none}, []int{s.change}, s.hops))
	}
}

// A parser's unknown-property policy doesn't describe a field the consumer
// explicitly handles. A retired operation affects each call site once.
func applicable(edges []*Edge, change Change) []*Edge {
	if change.Kind == "retire" {
		type location struct {
			file, symbol string
			line         int
		}
		seen := map[location]bool{}
		return slices.DeleteFunc(edges, func(e *Edge) bool {
			k := location{e.File, e.Symbol, e.Line}
			duplicate := seen[k]
			seen[k] = true
			return duplicate
		})
	}
	if slices.ContainsFunc(edges, func(e *Edge) bool { return e.Field != "*" || e.Use == "forward" }) {
		return slices.DeleteFunc(edges, func(e *Edge) bool {
			return e.Field == "*" && (e.Use == "tolerant" || e.Use == "strict" && change.Kind != "add")
		})
	}
	return edges
}

// A mapping for a parent object also renames its nested fields.
func (s branch) targetField(e Edge) string {
	if e.Target == "" || e.Target == "*" {
		return s.field
	}
	if e.Field == "*" {
		return e.Target
	}
	return e.Target + strings.TrimPrefix(s.field, e.Field)
}

func (s branch) consumerHop(o Operation, e Edge, id string, ch Change) Hop {
	target, use := s.targetField(e), e.Use
	if _, known := uses[use]; !known {
		use = "unknown"
	}
	label := uses[use]
	if ch.Kind == "retire" {
		target, label = "", useRetired
	}
	return hop(o, target, label, id)
}

func (t *traversal) recordUse(k groupKey, change int, hops []Hop) {
	g := t.index[k]
	if g == nil {
		g = &group{key: k, uses: map[int][]Hop{}}
		t.index[k] = g
		t.groups = append(t.groups, g)
	}
	g.uses[change] = hops
}

func nextDirection(e Edge) string {
	if e.Target == "" && e.Field != "*" {
		return ""
	}
	switch e.Use {
	case "request":
		return "input"
	case "forward", "derive":
		return "output"
	default:
		return ""
	}
}

func (t *traversal) follow(s branch, o Operation, e Edge) {
	ch := t.changes[s.change]
	id := t.reference(o, e)
	consumer := s.consumerHop(o, e, id, ch)
	// Sibling paths must not share writable space for the next hop.
	hops := make([]Hop, len(s.hops)+1)
	copy(hops, s.hops)
	hops[len(s.hops)] = consumer
	verdict := s.decide(ch, e, id)
	t.add(newPath(verdict, []int{s.change}, hops))
	if e.Group != "" && verdict.status != "excluded" && id != "" {
		t.recordUse(groupKey{o.ID, o.Version, e.Group}, s.change, hops)
	}
	next := nextDirection(e)
	if next == "" || ch.Kind == "retire" || o.Protocol == "ui" || verdict.status == "excluded" {
		return
	}
	t.walk(branch{key: key{o.ID, o.Version, next, consumer.Field}, change: s.change, hops: hops, ancestors: s.ancestors,
		uncertain: verdict.status == "unknown"})
}

func (t *traversal) combine() {
	for _, g := range t.groups {
		if len(g.uses) < 2 || t.stopped {
			continue
		}
		p := newPath(decision{"unknown", sharedUse.With("group", g.key.group), none}, nil, nil)
		for i := range t.changes {
			if h, ok := g.uses[i]; ok {
				p.Changes = append(p.Changes, i)
				p.Hops = append(p.Hops, h...)
			}
		}
		t.add(p)
	}
}

func (r *Result) count() {
	services, apis, features := map[string]bool{}, map[string]bool{}, map[string]bool{}
	for _, p := range r.Paths {
		switch p.Status {
		case "unknown":
			r.Stats.Unknown++
		case "excluded":
			r.Stats.Excluded++
		case "affected":
			r.Stats.Affected++
			last := p.Hops[len(p.Hops)-1]
			if last.protocol == "ui" {
				features[last.id] = true
			} else {
				services[last.Service] = true
				apis[last.id] = true
			}
		}
	}
	r.Stats.Services = len(services)
	r.Stats.APIs = len(apis)
	r.Stats.Features = len(features)
}
