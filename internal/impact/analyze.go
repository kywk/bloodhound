package impact

import (
	"errors"
	"fmt"
	"slices"
	"strings"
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
	operations map[string][]Operation
	edges      map[string][]Edge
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
		operations: map[string][]Operation{}, edges: map[string][]Edge{},
		index: map[groupKey]*group{}, refs: map[Evidence]string{}, changes: req.Changes,
		result:    Result{Gaps: append([]string{}, cat.Gaps...), Paths: []Path{}, Evidence: []Evidence{}},
		remaining: 100000,
	}
	var root Operation
	for _, o := range cat.Operations {
		t.operations[o.ID] = append(t.operations[o.ID], o)
		if o.ID == req.Operation && o.Version == req.Version && o.Protocol != "ui" {
			root = o
		}
	}
	if root.ID == "" {
		return Result{}, errors.New("所選版本中沒有可用的上游操作")
	}
	for _, e := range cat.Edges {
		t.edges[e.From] = append(t.edges[e.From], e)
	}
	for i, ch := range req.Changes {
		s := branch{key: key{root.ID, root.Version, ch.Direction, ch.Field}, change: i,
			hops: []Hop{hop(root, ch.Field, "上游變更", "")}}
		// A proposed addition cannot occur in the old schema. Start at the parent operation.
		if ch.Kind != "add" && ch.Kind != "retire" && !slices.ContainsFunc(root.Fields, func(f Field) bool {
			return f.Direction == ch.Direction && f.Path == ch.Field
		}) {
			s.uncertain = true
			t.add(Path{Status: "unknown", Reason: "此版本契約未收錄指定方向與欄位，仍列出可追查的候選", Hops: s.hops, Changes: []int{i}})
		}
		t.walk(s)
	}
	t.combine()
	t.result.count()
	return t.result, nil
}

func hop(op Operation, field, use, ref string) Hop {
	return Hop{Service: op.Service, Operation: op.Name, Version: op.Version, Field: field, Use: use, EvidenceID: ref, id: op.ID, protocol: op.Protocol}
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
		t.result.Gaps = append(t.result.Gaps, "到達查詢上限，其餘路徑待確認")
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
	reason := ""
	if slices.Contains(s.ancestors, s.key) {
		reason = "遇到回呼迴圈，停止重複展開"
	}
	if len(s.ancestors) >= 16 {
		reason = "達到 16 跳上限"
	}
	if reason != "" {
		t.add(Path{Status: "unknown", Reason: reason, Hops: s.hops, Changes: []int{s.change}})
		return
	}
	s.ancestors = append(s.ancestors, s.key)
	// Preserve consumer order and distinguish a missing mapping from an exclusion.
	type consumer struct{ id, version string }
	var order []consumer
	matches := map[consumer][]Edge{}
	for _, e := range t.edges[s.op] {
		t.remaining--
		if t.remaining <= 0 {
			t.limit()
			return
		}
		if e.Upstream != "" && e.Upstream != s.version {
			continue
		}
		k := consumer{e.To, e.Version}
		if _, ok := matches[k]; !ok {
			order = append(order, k)
			matches[k] = nil
		}
		if t.changes[s.change].Kind == "retire" || ((e.Direction == s.direction || e.Direction == "*") &&
			(e.Field == "*" || e.Field == s.field || ((e.Use == "forward" || e.Use == "derive") && strings.HasPrefix(s.field, e.Field+".")))) {
			matches[k] = append(matches[k], e)
		}
	}
	if len(order) == 0 && len(s.hops) == 1 {
		t.add(Path{Status: "unknown", Reason: "沒有可查證的消費端，請核對索引涵蓋範圍", Hops: s.hops, Changes: []int{s.change}})
	}
	for _, k := range order {
		if t.stopped {
			return
		}
		found := false
		for _, o := range t.operations[k.id] {
			if o.Version != k.version {
				continue
			}
			found = true
			edges := applicable(matches[k], t.changes[s.change])
			if len(edges) == 0 {
				edges = []Edge{{Use: "unknown"}}
			}
			for _, e := range edges {
				if t.stopped {
					return
				}
				t.follow(s, o, e)
			}
		}
		if !found {
			t.add(Path{Status: "unknown", Reason: "缺少對應的消費端版本", Hops: s.hops, Changes: []int{s.change}})
		}
	}
}

// A parser's unknown-property policy doesn't describe a field the consumer
// explicitly handles. A retired operation affects each call site once.
func applicable(edges []Edge, change Change) []Edge {
	if change.Kind == "retire" {
		type location struct {
			file, symbol string
			line         int
		}
		seen := map[location]bool{}
		return slices.DeleteFunc(edges, func(e Edge) bool {
			k := location{e.File, e.Symbol, e.Line}
			duplicate := seen[k]
			seen[k] = true
			return duplicate
		})
	}
	if slices.ContainsFunc(edges, func(e Edge) bool { return e.Field != "*" || e.Use == "forward" }) {
		return slices.DeleteFunc(edges, func(e Edge) bool {
			return e.Field == "*" && (e.Use == "tolerant" || e.Use == "strict" && change.Kind != "add")
		})
	}
	return edges
}

func (t *traversal) follow(s branch, o Operation, e Edge) {
	ch := t.changes[s.change]
	id := t.reference(o, e)
	target := e.Target
	if target == "" || target == "*" {
		target = s.field
	} else if e.Field != "*" && s.field != e.Field {
		target += strings.TrimPrefix(s.field, e.Field)
	}
	label := uses[e.Use]
	if label == "" {
		label = "用途待查"
	}
	if ch.Kind == "retire" {
		label = "呼叫已下架操作"
		target = ""
	}
	hops := append(slices.Clone(s.hops), hop(o, target, label, id))
	verdict := evaluate(ch, e, s.direction)
	if id == "" || s.uncertain {
		verdict = decision{"unknown", "缺少完整來源或上游映射仍待確認", ""}
	} else if e.Risk != "" && verdict.status == "affected" && ch.Kind == "semantic_change" {
		verdict.risk = e.Risk
	}
	t.add(Path{Status: verdict.status, Reason: verdict.reason, Risk: verdict.risk, Changes: []int{s.change}, Hops: hops})
	if e.Group != "" && verdict.status != "excluded" && id != "" {
		k := groupKey{o.ID, o.Version, e.Group}
		g := t.index[k]
		if g == nil {
			g = &group{key: k, uses: map[int][]Hop{}}
			t.index[k] = g
			t.groups = append(t.groups, g)
		}
		g.uses[s.change] = hops
	}
	if ch.Kind == "retire" || o.Protocol == "ui" || verdict.status == "excluded" {
		return
	}
	next := "output"
	switch e.Use {
	case "request":
		next = "input"
	case "forward", "derive":
	default:
		return
	}
	if e.Target == "" && e.Field != "*" {
		return
	}
	t.walk(branch{key: key{o.ID, o.Version, next, target}, change: s.change, hops: hops, ancestors: s.ancestors,
		uncertain: s.uncertain || id == "" || verdict.status == "unknown"})
}

func (t *traversal) combine() {
	for _, g := range t.groups {
		if len(g.uses) < 2 || t.stopped {
			continue
		}
		p := Path{Status: "unknown", Reason: "多欄位共同用於「" + g.key.group + "」，請比對新舊規則的組合效果"}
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
