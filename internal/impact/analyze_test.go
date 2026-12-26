package impact

import (
	"strings"
	"testing"
)

func operation(id string) Operation {
	return Operation{ID: id, Name: id, Service: id, Protocol: "http", Version: "v1", Fields: []Field{{"output", "location", "string"}}}
}
func edge(from, to, field, target, use string, line int) Edge {
	return Edge{From: from, Upstream: "v1", To: to, Version: "v1", Direction: "output", Field: field, Target: target, Use: use, Source: Source{File: to + ".java", Line: line}}
}
func analyze(t *testing.T, cat Catalog, c Change) Result {
	t.Helper()
	result, err := Analyze(cat, Request{Operation: "catalog", Version: "v1", Changes: []Change{c}})
	if err != nil {
		t.Fatal(err)
	}
	return result
}
func TestCallSitesDiamondAndCycle(t *testing.T) {
	var cat Catalog
	for _, id := range []string{"catalog", "summary", "search", "entry", "projector", "dynamic", "copy"} {
		cat.Operations = append(cat.Operations, operation(id))
	}
	cat.Edges = []Edge{
		edge("catalog", "summary", "location", "region", "forward", 1),
		edge("catalog", "search", "location", "filter", "request", 2),
		edge("catalog", "copy", "*", "*", "forward", 3),
		edge("summary", "entry", "region", "", "branch", 4),
		edge("copy", "entry", "location", "", "validate", 5),
		edge("catalog", "projector", "location", "", "ignore", 6),
		edge("catalog", "dynamic", "*", "", "unknown", 7),
	}
	cat.Edges[5].Complete = true
	c := Change{Kind: "remove", Field: "location", Direction: "output"}
	result := analyze(t, cat, c)
	if result.Stats != (Stats{Services: 4, APIs: 4, Affected: 5, Unknown: 1, Excluded: 1}) || len(result.Evidence) != 7 {
		t.Fatalf("unexpected result %+v", result)
	}
	routes := map[string]string{}
	for _, p := range result.Paths {
		var route []string
		for _, h := range p.Hops {
			route = append(route, h.Service+"."+h.Field)
		}
		routes[strings.Join(route, "/")] = p.Status
	}
	for _, route := range []string{"catalog.location/summary.region/entry.region", "catalog.location/copy.location/entry.location", "catalog.location/search.filter"} {
		if routes[route] != "affected" {
			t.Fatal(routes)
		}
	}
	cat.Edges = append(cat.Edges, edge("summary", "catalog", "region", "location", "forward", 8))
	cycled := analyze(t, cat, c)
	if cycled.Stats.Unknown != 2 || len(cycled.Paths) != 9 {
		t.Fatal(cycled)
	}
}

func TestParsersAndIncompleteEvidence(t *testing.T) {
	cat := Catalog{Operations: []Operation{operation("catalog"), operation("dto"), operation("projection")},
		Edges: []Edge{edge("catalog", "dto", "*", "", "strict", 1), edge("catalog", "projection", "*", "", "tolerant", 2)}}
	for i := range cat.Edges {
		cat.Edges[i].Complete = true
	}
	add := Change{Kind: "add", Field: "discountReason", Direction: "output"}
	if s := analyze(t, cat, add).Stats; s.Excluded != 1 || s.Affected != 1 {
		t.Fatal(s)
	}
	cat.Edges[1].Complete = false
	if s := analyze(t, cat, add).Stats; s.Excluded != 0 || s.Unknown != 1 {
		t.Fatal(s)
	}
	cat.Edges[1].Complete = true
	cat.Edges[1].Line = 0
	if s := analyze(t, cat, add).Stats; s.Excluded != 0 || s.Unknown != 1 {
		t.Fatal(s)
	}
	enum := edge("catalog", "dto", "location", "", "strict", 4)
	enum.Complete = true
	enum.Accepts = []string{"town", "city"}
	cat.Edges = append(cat.Edges, enum)
	for _, kind := range []string{"add_enum_value", "type_change"} {
		c := Change{Kind: kind, Direction: "output", Field: "location", After: "postal"}
		res := analyze(t, cat, c)
		if len(res.Paths) != 2 || res.Paths[0].Status != "affected" || !strings.Contains(res.Paths[0].Risk, "postal") {
			t.Fatal(res)
		}
		c.After = "city"
		if s := analyze(t, cat, c).Stats; s.Excluded != 1 || s.Affected != 0 {
			t.Fatal(s)
		}
	}
}

func TestUnknownCannotBecomeConfirmedDownstream(t *testing.T) {
	cat := Catalog{Operations: []Operation{operation("catalog"), operation("dto"), operation("entry")},
		Edges: []Edge{edge("catalog", "dto", "location", "place", "forward", 0), edge("dto", "entry", "place", "", "display", 2)}}
	c := Change{Kind: "remove", Direction: "output", Field: "location"}
	if s := analyze(t, cat, c).Stats; s.Unknown != 2 || s.Affected != 0 {
		t.Fatal(s)
	}
	cat.Edges[0].Line = 1
	cat.Edges[0].Upstream = "old"
	if s := analyze(t, cat, c).Stats; s.Unknown != 1 || s.Affected != 0 {
		t.Fatal(s)
	}
	cat.Edges[0].Upstream = "v1"
	cat.Edges[0].Version = "missing"
	if s := analyze(t, cat, c).Stats; s.Unknown != 1 || s.Affected != 0 {
		t.Fatal(s)
	}
	cat.Edges[0].Version = "v1"
	cat.Edges = append(cat.Edges, cat.Edges[0])
	if s := analyze(t, cat, Change{Kind: "retire"}).Stats; s.Affected != 1 {
		t.Fatal(s)
	}
}

func TestEdgeBudgetIncludesLastPermittedEdge(t *testing.T) {
	cat := Catalog{Operations: []Operation{operation("catalog"), operation("consumer")}, Edges: make([]Edge, 100000)}
	for i := range cat.Edges {
		cat.Edges[i] = Edge{From: "catalog", Upstream: "old"}
	}
	cat.Edges[99999] = edge("catalog", "consumer", "location", "", "display", 1)
	change := Change{Kind: "remove", Direction: "output", Field: "location"}
	if result := analyze(t, cat, change); result.Stats.Affected != 1 || len(result.Gaps) != 0 {
		t.Fatalf("at limit: %+v", result)
	}
	cat.Edges = append(cat.Edges, cat.Edges[0])
	if result := analyze(t, cat, change); len(result.Gaps) != 1 || !strings.Contains(result.Gaps[0], "查詢上限") {
		t.Fatalf("over limit: %+v", result)
	}
}

func TestNestedRenameAndSharedUseOrder(t *testing.T) {
	root := operation("catalog")
	root.Fields = []Field{{"output", "location.city", "string"}, {"output", "location.zip", "string"}}
	cat := Catalog{Operations: []Operation{root, operation("mapper"), operation("search"), operation("check")},
		Edges: []Edge{
			edge("catalog", "mapper", "location", "address", "forward", 1),
			edge("mapper", "search", "address.city", "town", "request", 2),
			edge("mapper", "search", "address.zip", "postal", "request", 3),
			edge("search", "check", "town", "", "validate", 4),
			edge("search", "check", "postal", "", "validate", 5),
		}}
	for i := 3; i < 5; i++ {
		cat.Edges[i].Direction = "input"
		cat.Edges[i].Group = "address check"
	}
	cat.Edges[4].Risk = "核對郵遞區號"
	r, err := Analyze(cat, Request{Operation: "catalog", Version: "v1", Changes: []Change{
		{Kind: "semantic_change", Direction: "output", Field: "location.zip", Before: "a", After: "b"},
		{Kind: "remove", Direction: "output", Field: "location.city"},
	}})
	if err != nil || len(r.Paths) != 7 || len(r.Evidence) != 5 {
		t.Fatal(err, r)
	}
	combined := r.Paths[6]
	if combined.Status != "unknown" || len(combined.Changes) != 2 || combined.Changes[0] != 0 || combined.Changes[1] != 1 ||
		r.Paths[2].Risk != "核對郵遞區號" || r.Stats.Affected != 6 {
		t.Fatal(r.Paths)
	}
	var got []string
	for _, h := range combined.Hops {
		got = append(got, h.Field+":"+h.EvidenceID)
	}
	if strings.Join(got, ",") != "location.zip:,address.zip:e1,postal:e2,postal:e3,location.city:,address.city:e1,town:e4,town:e5" {
		t.Fatal(got)
	}
}
