package site

import (
	"cmp"
	"context"
	"io/fs"
	"net/http"
	"path/filepath"
	"slices"
	"strings"

	"bloodhound/internal/impact"
)

const siteLimit = 20

type graphNode struct {
	ID       string `json:"id"`
	Service  string `json:"service"`
	Protocol string `json:"protocol"`
	Module   string `json:"module,omitempty"`
	Name     string `json:"name"`
	Version  string `json:"version"`
}

type graphLink struct {
	Caller    int             `json:"caller"`
	Callee    int             `json:"callee"`
	Basis     string          `json:"basis"`
	SiteCount int             `json:"siteCount"`
	Sites     []impact.Source `json:"sites"`
}

// Catalog edges run from provider to consumer. This is the only place that
// turns them around, so every link reads caller to callee.
func callGraph(c impact.Catalog) ([]graphNode, []graphLink, []string) {
	nodes := make([]graphNode, 0, len(c.Operations))
	for _, o := range c.Operations {
		nodes = append(nodes, graphNode{o.ID, o.Service, o.Protocol, o.Module, o.Name, o.Version})
	}
	slices.SortFunc(nodes, func(a, b graphNode) int {
		return cmp.Or(cmp.Compare(a.Service, b.Service), cmp.Compare(a.Name, b.Name),
			cmp.Compare(a.Version, b.Version), cmp.Compare(a.ID, b.ID))
	})
	index := make(map[operationVersion]int, len(nodes))
	versions := map[string][]int{}
	for i, n := range nodes {
		index[operationVersion{n.ID, n.Version}] = i
		versions[n.ID] = append(versions[n.ID], i)
	}

	type pair struct{ caller, callee int }
	grouped := map[pair]*graphLink{}
	gaps := slices.Clone(c.Gaps)
	for _, e := range c.Edges {
		// Supplying a parameter does not mean either side calls the other.
		if e.Relation == "supply" {
			continue
		}
		caller, ok := index[operationVersion{e.To, e.Version}]
		if !ok {
			continue // selection already reported this gap
		}
		callees := versions[e.From]
		if e.Upstream != "" {
			callees = nil
			if i, ok := index[operationVersion{e.From, e.Upstream}]; ok {
				callees = []int{i}
			}
		}
		if len(callees) == 0 {
			gaps = append(gaps, "部分呼叫的提供端不在目前範圍內")
		}
		for _, callee := range callees {
			key := pair{caller, callee}
			link := grouped[key]
			if link == nil {
				link = &graphLink{Caller: caller, Callee: callee, Basis: "inferred", Sites: []impact.Source{}}
				grouped[key] = link
			}
			if e.File == "" {
				continue
			}
			link.Sites = append(link.Sites, impact.Source{File: e.File, Line: e.Line, Symbol: e.Symbol})
			// Reviewed mappings leave the relation empty and define a consumer as a caller.
			if (e.Relation == "" || e.Relation == "call") && (e.Line > 0 || e.Symbol != "") {
				link.Basis = "call"
			}
		}
	}
	links := make([]graphLink, 0, len(grouped))
	for _, link := range grouped {
		slices.SortFunc(link.Sites, func(a, b impact.Source) int {
			return cmp.Or(cmp.Compare(a.File, b.File), cmp.Compare(a.Line, b.Line), cmp.Compare(a.Symbol, b.Symbol))
		})
		link.Sites = slices.Compact(link.Sites)
		link.SiteCount = len(link.Sites)
		link.Sites = link.Sites[:min(siteLimit, len(link.Sites))]
		links = append(links, *link)
	}
	slices.SortFunc(links, func(a, b graphLink) int {
		return cmp.Or(cmp.Compare(a.Caller, b.Caller), cmp.Compare(a.Callee, b.Callee))
	})
	slices.Sort(gaps)
	return nodes, links, slices.Compact(gaps)
}

func (s *Server) graph(w http.ResponseWriter, r *http.Request, a identity) {
	scope, ok := queryScope(w, r, a.p)
	if !ok {
		return
	}
	c, err := loadCatalog(r.Context(), a.p, a.user, scope, "")
	if err != nil {
		fail(w, 400, err.Error())
		return
	}
	nodes, links, gaps := callGraph(c)
	respond(w, r, 200, map[string]any{"project": a.p.ID, "user": a.user, "demo": a.p.Demo,
		"environment": scope.Environment, "at": scope.At, "environments": a.p.Environments,
		"nodes": nodes, "links": links, "gaps": gaps})
}

// An operation expands into at most this many methods and calls.
const internalNodes, internalLinks = 300, 1000

type internalNode struct {
	Name    string `json:"name"`
	Kind    string `json:"kind"`
	File    string `json:"file"`
	Line    int    `json:"line"`
	EndLine int    `json:"endLine"`
}

type internalLink struct {
	Caller int    `json:"caller"`
	Callee int    `json:"callee"`
	Basis  string `json:"basis"`
	Lines  []int  `json:"lines"`
}

type internalGraph struct {
	State     string         `json:"state"`
	Entry     int            `json:"entry"`
	Truncated bool           `json:"truncated"`
	Nodes     []internalNode `json:"nodes"`
	Links     []internalLink `json:"links"`
	Gaps      []string       `json:"gaps"`
}

type internalQuery struct {
	View      string `json:"view"`
	Project   string `json:"project"`
	User      string `json:"user"`
	Service   string `json:"service"`
	Operation string `json:"operation"`
	Version   string `json:"version"`
	Protocol  string `json:"protocol"`
}

func noInternals(state string, gaps ...string) internalGraph {
	return internalGraph{State: state, Nodes: []internalNode{}, Links: []internalLink{}, Gaps: append([]string{}, gaps...)}
}

func (g internalGraph) valid() bool {
	if len(g.Nodes) > internalNodes || len(g.Links) > internalLinks || g.Entry < 0 || g.Entry >= len(g.Nodes) {
		return false
	}
	for _, n := range g.Nodes {
		if n.Name == "" || n.Kind == "" || !fs.ValidPath(n.File) || strings.Contains(n.File, "\\") || n.Line < 1 || n.EndLine < n.Line {
			return false
		}
	}
	for _, l := range g.Links {
		if min(l.Caller, l.Callee) < 0 || max(l.Caller, l.Callee) >= len(g.Nodes) || l.Basis != "call" && l.Basis != "inferred" {
			return false
		}
	}
	return true
}

// The adapter checks the reader before it opens an index. Its answer is still
// untrusted output, so only a well-formed graph passes.
func (s *Server) loadInternals(ctx context.Context, a identity, q internalQuery) internalGraph {
	const reason = "無法取得這個版本的內部方法。"
	var g internalGraph
	switch {
	case a.p.Demo:
		var known map[string]internalGraph
		if readFile(filepath.Join(filepath.Dir(s.demo), "internals.json"), &known) != nil {
			return noInternals("unavailable", reason)
		}
		g = known[q.Operation+"@"+q.Version]
	case len(a.p.Adapter) == 0 || runAdapter(ctx, a.p, q, &g) != nil:
		return noInternals("unavailable", reason)
	}
	switch {
	case g.State == "restricted":
		return noInternals("restricted")
	case g.State == "unavailable" && len(g.Gaps) > 0:
		return noInternals("unavailable", g.Gaps...)
	case g.State != "available" || !g.valid():
		return noInternals("unavailable", reason)
	}
	if g.Links == nil {
		g.Links = []internalLink{}
	}
	if g.Gaps == nil {
		g.Gaps = []string{}
	}
	for i := range g.Links {
		if g.Links[i].Lines == nil {
			g.Links[i].Lines = []int{}
		}
	}
	return g
}

func (s *Server) internals(w http.ResponseWriter, r *http.Request, a identity) {
	v := r.URL.Query()
	q := internalQuery{View: "internals", Project: a.p.ID, User: a.user, Service: v.Get("service"),
		Operation: v.Get("operation"), Version: v.Get("version"), Protocol: v.Get("protocol")}
	if q.Service == "" || q.Operation == "" || q.Version == "" || q.Protocol != "http" && q.Protocol != "ui" {
		fail(w, 400, "請指定服務、操作、版本，以及 http 或 ui 協定")
		return
	}
	respond(w, r, 200, s.loadInternals(r.Context(), a, q))
}
