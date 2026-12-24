package site

import (
	"encoding/json"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"

	"bloodhound/internal/ai"
	"bloodhound/internal/impact"
)

type graphView struct {
	Project, User, Environment, At string
	Environments, Gaps             []string
	Nodes                          []struct{ ID, Service, Protocol, Module, Name, Version string }
	Links                          []struct {
		Caller, Callee, SiteCount int
		Basis                     string
		Sites                     []impact.Source
	}
}

func readGraph(t *testing.T, s *Server, query string) graphView {
	t.Helper()
	w := call(s, "analyst", "demo", "GET", "/api/graph"+query, "")
	var g graphView
	if w.Code != 200 || json.Unmarshal(w.Body.Bytes(), &g) != nil {
		t.Fatal(w.Code, w.Body.String())
	}
	if g.Nodes == nil || g.Links == nil || g.Gaps == nil {
		t.Fatal("empty collections must be arrays", w.Body.String())
	}
	return g
}

// lines describes each link as "caller@version > callee@version basis count".
func (g graphView) lines() []string {
	out := []string{}
	for _, l := range g.Links {
		a, b := g.Nodes[l.Caller], g.Nodes[l.Callee]
		out = append(out, a.ID+"@"+a.Version+" > "+b.ID+"@"+b.Version+" "+l.Basis)
	}
	return out
}

func graphOf(t *testing.T, cat impact.Catalog, query string) graphView {
	t.Helper()
	s, p := fixture(t, ai.Provider{})
	if err := persist(p.Sources[0], cat); err != nil {
		t.Fatal(err)
	}
	return readGraph(t, s, query)
}

func operation(id, version string) impact.Operation {
	return impact.Operation{ID: id, Service: id, Name: id, Protocol: "http", Version: version}
}

func TestGraphPointsFromCallerToCallee(t *testing.T) {
	s, _ := fixture(t, ai.Provider{})
	g := readGraph(t, s, "")
	want := []string{
		"audit:POST /audit@1.1.0 > orders:GET /orders/{id}@2.1.0 call",
		"billing:GET /invoices/{id}@1.4.0 > orders:GET /orders/{id}@2.1.0 call",
		"orders:GET /orders/{id}@2.1.0 > sap:SD:Z_DEMO_ORDER@2026.12 call",
		"portal:feature/order@3.0.0 > orders:GET /orders/{id}@2.1.0 call",
		"portal:feature/checkout@3.0.0 > billing:GET /invoices/{id}@1.4.0 call",
		"legacy:GET /receipts/{id}@1.0.0 > orders:GET /orders/{id}@2.1.0 call",
		"status:GET /orders/{id}/status@1.0.0 > orders:GET /orders/{id}@2.1.0 call",
	}
	got := g.lines()
	slices.Sort(got)
	slices.Sort(want)
	if !slices.Equal(got, want) || len(g.Nodes) != 8 || len(g.Gaps) != 0 {
		t.Fatal(got, len(g.Nodes), g.Gaps)
	}
	for _, l := range g.Links {
		if g.Nodes[l.Callee].Protocol != "sap" {
			continue
		}
		if l.SiteCount != 6 || len(l.Sites) != 6 || l.Sites[0].File != "OrderClient.java" || l.Sites[0].Line != 2 {
			t.Fatal(l)
		}
	}
	at := url.QueryEscape("2026-12-25T00:00:00Z")
	body := func() string { return call(s, "analyst", "demo", "GET", "/api/graph?at="+at, "").Body.String() }
	first := body()
	if first != body() || strings.Contains(first, "excerpt") || strings.Contains(first, "AMOUNT") {
		t.Fatal("unstable response or field content", first)
	}
}

func TestGraphAggregatesAndGradesRelations(t *testing.T) {
	edge := func(to, relation, file string, line int) impact.Edge {
		return impact.Edge{From: "api", To: to, Version: "v1", Upstream: "v1", Field: "f", Relation: relation,
			Source: impact.Source{File: file, Line: line, Excerpt: "secret"}}
	}
	cat := impact.Catalog{Operations: []impact.Operation{operation("api", "v1")}}
	for _, id := range []string{"both", "called", "flow", "located", "many", "supplied"} {
		cat.Operations = append(cat.Operations, operation(id, "v1"))
	}
	cat.Edges = []impact.Edge{
		edge("both", "flow", "B.java", 9), edge("both", "call", "B.java", 3), edge("both", "call", "B.java", 3), edge("both", "", "A.java", 7),
		edge("called", "call", "C.java", 1),
		edge("flow", "flow", "F.java", 1),
		edge("located", "call", "", 0),
		edge("supplied", "supply", "S.java", 1),
	}
	for i := range 25 {
		cat.Edges = append(cat.Edges, edge("many", "call", "M.java", 25-i))
	}
	g := graphOf(t, cat, "")
	want := []string{"both@v1 > api@v1 call", "called@v1 > api@v1 call", "flow@v1 > api@v1 inferred",
		"located@v1 > api@v1 inferred", "many@v1 > api@v1 call"}
	if !slices.Equal(g.lines(), want) {
		t.Fatal(g.lines())
	}
	sites := []impact.Source{{File: "A.java", Line: 7}, {File: "B.java", Line: 3}, {File: "B.java", Line: 9}}
	if !slices.Equal(g.Links[0].Sites, sites) || g.Links[0].SiteCount != 3 {
		t.Fatal(g.Links[0])
	}
	if g.Links[3].Sites == nil || g.Links[3].SiteCount != 0 {
		t.Fatal(g.Links[3])
	}
	if many := g.Links[4]; many.SiteCount != 25 || len(many.Sites) != 20 || many.Sites[19].Line != 20 {
		t.Fatal(many)
	}
}

func TestGraphVersionsAndGaps(t *testing.T) {
	old := operation("api", "v0")
	old.Candidate = true
	cat := impact.Catalog{
		Operations: []impact.Operation{old, operation("api", "v1"), operation("api", "v2"), operation("web", "v1"), operation("web", "v2")},
		Edges: []impact.Edge{
			{From: "api", To: "web", Version: "v1", Source: impact.Source{File: "a.js", Line: 1}},
			{From: "api", To: "web", Version: "v2", Upstream: "v2", Source: impact.Source{File: "a.js", Line: 1}},
		},
		Gaps: []string{"synthetic gap"},
	}
	g := graphOf(t, cat, "")
	want := []string{"web@v1 > api@v1 call", "web@v1 > api@v2 call", "web@v2 > api@v2 call"}
	if len(g.Nodes) != 4 || !slices.Equal(g.lines(), want) || !slices.Equal(g.Gaps, []string{"synthetic gap"}) {
		t.Fatal(g)
	}
	// Neither an unselected version nor an unindexed provider becomes a node.
	cat.Edges = append(cat.Edges,
		impact.Edge{From: "api", To: "web", Version: "v1", Upstream: "v0", Source: impact.Source{File: "a.js", Line: 2}},
		impact.Edge{From: "hidden-provider", To: "web", Version: "v1"},
		impact.Edge{From: "hidden-supplier", To: "web", Version: "v1", Relation: "supply"})
	g = graphOf(t, cat, "")
	if len(g.Nodes) != 4 || !slices.Equal(g.lines(), want) ||
		!slices.Equal(g.Gaps, []string{"synthetic gap", "部分呼叫的提供端不在目前範圍內"}) {
		t.Fatal(g)
	}
	pins := url.QueryEscape(`{"api":["v1"],"missing":["v9"]}`)
	g = graphOf(t, cat, "?versions="+pins)
	if !slices.Equal(g.lines(), want[:1]) || !slices.ContainsFunc(g.Gaps, func(s string) bool { return strings.Contains(s, "missing@v9") }) {
		t.Fatal(g)
	}
}

func TestGraphAuthorizationAndRevocation(t *testing.T) {
	s, p := fixture(t, ai.Provider{})
	for _, tc := range []struct {
		user, project, query string
		want                 int
	}{
		{"", "demo", "", 401}, {"stranger", "demo", "", 401}, {"analyst", "other", "", 401},
		{"analyst", "demo", "?environment=production", 400}, {"analyst", "demo", "?at=yesterday", 400},
		{"analyst", "demo", "?versions=%7B", 400}, {"analyst", "demo", "?versions=%7B%22a%22%3A%5B%5D%7D", 400},
	} {
		if w := call(s, tc.user, tc.project, "GET", "/api/graph"+tc.query, ""); w.Code != tc.want {
			t.Fatal(tc, w.Code, w.Body.String())
		}
	}
	// The adapter decides on every read, so nothing survives its refusal.
	part := filepath.Join(t.TempDir(), "part.json")
	if err := persist(part, impact.Catalog{Operations: []impact.Operation{operation("private", "v1")}}); err != nil {
		t.Fatal(err)
	}
	p.Adapter = []string{"cat", part}
	if err := persist(s.cfg, config{ProxyKeyEnv: "PROXY_KEY", Projects: []Project{p}}); err != nil {
		t.Fatal(err)
	}
	if g := readGraph(t, s, ""); len(g.Nodes) != 9 {
		t.Fatal(len(g.Nodes))
	}
	if err := os.Remove(part); err != nil {
		t.Fatal(err)
	}
	w := call(s, "analyst", "demo", "GET", "/api/graph", "")
	if w.Code != 400 || strings.Contains(w.Body.String(), "private") || strings.Contains(w.Body.String(), part) {
		t.Fatal(w.Code, w.Body.String())
	}
	delete(p.Readers, "analyst")
	if err := persist(s.cfg, config{ProxyKeyEnv: "PROXY_KEY", Projects: []Project{p}}); err != nil {
		t.Fatal(err)
	}
	if w := call(s, "analyst", "demo", http.MethodGet, "/api/graph", ""); w.Code != 401 {
		t.Fatal(w.Code)
	}
}
