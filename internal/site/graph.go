package site

import (
	"cmp"
	"net/http"
	"slices"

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
	respond(w, 200, map[string]any{"project": a.p.ID, "user": a.user, "demo": a.p.Demo,
		"environment": scope.Environment, "at": scope.At, "environments": a.p.Environments,
		"nodes": nodes, "links": links, "gaps": gaps})
}
