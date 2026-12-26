package site

import (
	"bytes"
	"encoding/json"
	"fmt"
	"math/rand/v2"
	"net/http/httptest"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	"bloodhound/internal/ai"
	"bloodhound/internal/impact"
)

const exploreAt = "2026-12-25T00:00:00Z"

func explorerFixture(t *testing.T) (*Server, Project) {
	t.Helper()
	s, p := fixture(t, ai.Provider{})
	t.Setenv("EXPLORER_KEY", "explorer")
	p.Explorer = &Explorer{KeyEnv: "EXPLORER_KEY", User: "analyst"}
	saveProjects(t, s, p)
	return s, p
}

func saveProjects(t *testing.T, s *Server, projects ...Project) {
	t.Helper()
	if err := persist(s.cfg, config{ProxyKeyEnv: "PROXY_KEY", Projects: projects}); err != nil {
		t.Fatal(err)
	}
}

// ask returns the tool's JSON answer, or its error text.
func ask(t *testing.T, s *Server, name string, args map[string]any, out any) string {
	t.Helper()
	body, _ := json.Marshal(map[string]any{"jsonrpc": "2.0", "id": 1, "method": "tools/call",
		"params": map[string]any{"name": name, "arguments": args}})
	w := call(s, "explorer", "", "POST", "/mcp/demo/explore", string(body))
	var reply struct {
		Error  *struct{ Message string }
		Result struct {
			IsError           bool
			StructuredContent json.RawMessage
			Content           []struct{ Text string }
		}
	}
	if w.Code != 200 || json.Unmarshal(w.Body.Bytes(), &reply) != nil {
		t.Fatal(w.Code, w.Body.String())
	}
	if reply.Error != nil {
		return reply.Error.Message
	}
	if reply.Result.IsError {
		return reply.Result.Content[0].Text
	}
	if err := json.Unmarshal(reply.Result.StructuredContent, out); err != nil {
		t.Fatal(err, w.Body.String())
	}
	return ""
}

type traceView struct {
	Environment, At           string
	Nodes                     []traceNodeView
	Links                     []graphLink
	Gaps                      []string
	DepthLimited, SizeLimited bool
}
type traceNodeView struct {
	ID, Service, Protocol, Module, Name, Version string
	Level                                        int
}

func (v traceView) lines() []string {
	out := []string{}
	for _, l := range v.Links {
		out = append(out, v.Nodes[l.Caller].ID+" > "+v.Nodes[l.Callee].ID)
	}
	return out
}

func traceCalls(t *testing.T, s *Server, id, version, direction string, depth int) traceView {
	t.Helper()
	args := map[string]any{"operation": id, "version": version, "at": exploreAt}
	if direction != "" {
		args["direction"] = direction
	}
	if depth != 0 {
		args["depth"] = depth
	}
	var v traceView
	if problem := ask(t, s, "trace_calls", args, &v); problem != "" {
		t.Fatal(problem)
	}
	if v.Nodes == nil || v.Links == nil || v.Gaps == nil {
		t.Fatal("empty collections must be arrays")
	}
	return v
}

func TestExplorerCredentialIsIsolated(t *testing.T) {
	s, p := explorerFixture(t)
	second := p
	second.ID, second.MCPKeyEnv, second.Explorer = "second", "", nil
	saveProjects(t, s, p, second)
	list := `{"jsonrpc":"2.0","id":1,"method":"tools/list"}`
	for _, tc := range []struct {
		key, path string
		want      int
	}{
		{"explorer", "/mcp/demo/explore", 200}, {"agent", "/mcp/demo", 200},
		{"agent", "/mcp/demo/explore", 401}, {"proxy", "/mcp/demo/explore", 401},
		{"", "/mcp/demo/explore", 401}, {"explorer", "/mcp/demo", 401},
		{"explorer", "/mcp/second/explore", 401}, {"", "/mcp/second/explore", 401},
		{"explorer", "/mcp/missing/explore", 401},
	} {
		w := call(s, tc.key, "demo", "POST", tc.path, list)
		if w.Code != tc.want {
			t.Fatal(tc, w.Code, w.Body.String())
		}
		explorer, evidence := strings.Contains(w.Body.String(), "trace_calls"), strings.Contains(w.Body.String(), "read_impact_evidence")
		if w.Code == 200 && (explorer != strings.HasSuffix(tc.path, "/explore") || evidence == explorer) {
			t.Fatal(tc, w.Body.String())
		}
	}
	// The key cannot act as a site login.
	r := httptest.NewRequest("GET", "http://127.0.0.1/api/graph", nil)
	r.Header.Set("Authorization", "Bearer explorer")
	r.Header.Set("X-Bloodhound-Project", "demo")
	r.Header.Set("X-Bloodhound-User", "analyst")
	w := httptest.NewRecorder()
	if s.ServeHTTP(w, r); w.Code != 401 {
		t.Fatal(w.Code)
	}
	t.Setenv("EXPLORER_KEY", "")
	if w := call(s, "", "demo", "POST", "/mcp/demo/explore", list); w.Code != 401 {
		t.Fatal("an unset key must not authenticate", w.Code)
	}
}

func TestExplorerConfiguration(t *testing.T) {
	s, p := explorerFixture(t)
	other := p
	other.ID, other.MCPKeyEnv, other.Explorer = "second", "OTHER_MCP", nil
	other.Destinations = []Destination{{Mode: "a2a", KeyEnv: "OUTBOUND_KEY"}}
	for name, tc := range map[string]struct {
		explorer Explorer
		ok       bool
	}{
		"separate key":         {Explorer{"EXPLORER_KEY", "analyst"}, true},
		"missing key":          {Explorer{"", "analyst"}, false},
		"site key":             {Explorer{"PROXY_KEY", "analyst"}, false},
		"case key":             {Explorer{"MCP_KEY", "analyst"}, false},
		"another case key":     {Explorer{"OTHER_MCP", "analyst"}, false},
		"outbound key":         {Explorer{"OUTBOUND_KEY", "analyst"}, false},
		"another explorer key": {Explorer{"SHARED_KEY", "analyst"}, false},
	} {
		first, second := p, other
		first.Explorer = &tc.explorer
		if tc.explorer.KeyEnv == "SHARED_KEY" {
			second.Explorer = &tc.explorer
		}
		saveProjects(t, s, first, second)
		if _, err := s.config(); (err == nil) != tc.ok {
			t.Fatal(name, err)
		}
	}
}

func TestExplorerFollowsItsReader(t *testing.T) {
	s, p := explorerFixture(t)
	dir := t.TempDir()
	request, part := filepath.Join(dir, "request.json"), filepath.Join(dir, "part.json")
	if err := persist(part, impact.Catalog{Operations: []impact.Operation{operation("private", "v1")}}); err != nil {
		t.Fatal(err)
	}
	p.Adapter = []string{"sh", "-c", `cat >"$0"; cat "$1"`, request, part}
	saveProjects(t, s, p)
	var found struct{ Total int }
	if problem := ask(t, s, "search_operations", map[string]any{"query": "private"}, &found); problem != "" || found.Total != 1 {
		t.Fatal(problem, found)
	}
	var sent struct{ User string }
	if readFile(request, &sent) != nil || sent.User != "analyst" {
		t.Fatal("every read uses the bound reader", sent)
	}
	// The source withdraws access: earlier answers do not survive.
	if err := os.Remove(part); err != nil {
		t.Fatal(err)
	}
	for name, args := range map[string]map[string]any{
		"search_operations": {"query": "private"}, "trace_calls": {"operation": "private", "version": "v1"},
	} {
		if problem := ask(t, s, name, args, nil); problem == "" || strings.Contains(problem, dir) || strings.Contains(problem, "private") {
			t.Fatal(name, problem)
		}
	}
	// The site removes the reader: only this endpoint stops.
	p.Adapter = nil
	delete(p.Readers, "analyst")
	saveProjects(t, s, p)
	if w := call(s, "explorer", "", "POST", "/mcp/demo/explore", `{"jsonrpc":"2.0","id":1,"method":"tools/list"}`); w.Code != 401 {
		t.Fatal(w.Code, w.Body.String())
	}
	if w := call(s, "owner", "demo", "GET", "/api/graph", ""); w.Code != 200 {
		t.Fatal("removing the bound reader must not stop the site", w.Code)
	}
}

func TestExplorerSearch(t *testing.T) {
	s, p := explorerFixture(t)
	type answer struct {
		Environment, At string
		Total           int
		Gaps            []string
		Operations      []struct {
			ID, Service, Protocol, Module, Name, Version string
			Callers, Callees                             int
		}
	}
	var a answer
	if problem := ask(t, s, "search_operations", map[string]any{"query": "ORDERS  get", "at": exploreAt}, &a); problem != "" {
		t.Fatal(problem)
	}
	if a.Total == 0 || a.Total != len(a.Operations) || a.At != exploreAt || a.Environment != "demo" || a.Gaps == nil {
		t.Fatal(a)
	}
	for _, o := range a.Operations {
		if o.ID == "orders:GET /orders/{id}" && (o.Callers != 5 || o.Callees != 1 || o.Version != "2.1.0") {
			t.Fatal(o)
		}
	}
	for _, args := range []map[string]any{
		{"query": "x", "environment": "production"}, {"query": "x", "at": "yesterday"}, {"environment": "demo"},
	} {
		if ask(t, s, "search_operations", args, nil) == "" {
			t.Fatal("accepted", args)
		}
	}
	var cat impact.Catalog
	for i := range 60 {
		cat.Operations = append(cat.Operations, operation(fmt.Sprintf("api-%02d", i), "v1"))
	}
	if err := persist(p.Sources[0], cat); err != nil {
		t.Fatal(err)
	}
	a = answer{}
	if ask(t, s, "search_operations", map[string]any{"query": "api"}, &a); a.Total != 60 || len(a.Operations) != 50 || a.Operations[0].ID != "api-00" {
		t.Fatal(a.Total, len(a.Operations))
	}
	a = answer{}
	if ask(t, s, "search_operations", map[string]any{"query": "nothing"}, &a); a.Total != 0 || a.Operations == nil {
		t.Fatal(a)
	}
}

func pairCatalog(size int, pairs [][2]int) impact.Catalog {
	name := func(i int) string { return fmt.Sprintf("n%03d", i) }
	var cat impact.Catalog
	for i := range size {
		cat.Operations = append(cat.Operations, operation(name(i), "v1"))
	}
	for i, p := range pairs {
		cat.Edges = append(cat.Edges, impact.Edge{From: name(p[1]), To: name(p[0]), Version: "v1", Upstream: "v1", Field: "secret-field",
			Source: impact.Source{File: "A.java", Line: i + 1, Excerpt: "secret"}})
	}
	return cat
}

func TestTraceDirectionAndLimits(t *testing.T) {
	s, p := explorerFixture(t)
	use := func(size int, pairs [][2]int) {
		t.Helper()
		if err := persist(p.Sources[0], pairCatalog(size, pairs)); err != nil {
			t.Fatal(err)
		}
	}
	// 0 > 1 > 2 > 3 > 4, and 5 shares the callee 2.
	use(6, [][2]int{{0, 1}, {1, 2}, {2, 3}, {3, 4}, {5, 2}})
	for _, tc := range []struct {
		direction string
		depth     int
		want      string
		limited   bool
	}{
		{"callees", 1, "n001 > n002", true},
		{"callees", 2, "n001 > n002,n002 > n003", true},
		{"callees", 8, "n001 > n002,n002 > n003,n003 > n004", false},
		{"callers", 0, "n000 > n001", false},
		{"both", 1, "n001 > n002,n000 > n001", true},
		{"", 0, "n001 > n002,n002 > n003,n000 > n001,n003 > n004", false},
	} {
		v := traceCalls(t, s, "n001", "v1", tc.direction, tc.depth)
		if got := strings.Join(v.lines(), ","); got != tc.want || v.DepthLimited != tc.limited || v.SizeLimited {
			t.Fatal(tc, got, v.DepthLimited, v.SizeLimited)
		}
		if v.Nodes[0].ID != "n001" || v.Nodes[0].Level != 0 {
			t.Fatal("the start comes first", v.Nodes[0])
		}
	}
	use(3, [][2]int{{0, 1}, {1, 2}, {2, 0}, {0, 0}})
	if v := traceCalls(t, s, "n000", "v1", "callees", 8); len(v.Nodes) != 3 || len(v.Links) != 4 || v.DepthLimited {
		t.Fatal("a cycle ends", v)
	}
	star := [][2]int{}
	for i := range 320 {
		star = append(star, [2]int{0, i + 1})
	}
	use(321, star)
	if v := traceCalls(t, s, "n000", "v1", "", 1); len(v.Nodes) != 300 || len(v.Links) != 299 || !v.SizeLimited || v.DepthLimited {
		t.Fatal(len(v.Nodes), len(v.Links), v.SizeLimited, v.DepthLimited)
	}
	dense := [][2]int{}
	for i := range 40 {
		for j := range 40 {
			dense = append(dense, [2]int{i, j})
		}
	}
	use(40, dense)
	if v := traceCalls(t, s, "n000", "v1", "", 1); len(v.Links) != 1000 || !v.SizeLimited {
		t.Fatal(len(v.Links), v.SizeLimited)
	}
	for name, args := range map[string]map[string]any{
		"unknown":        {"operation": "n999", "version": "v1"},
		"other version":  {"operation": "n000", "version": "v2"},
		"no version":     {"operation": "n000"},
		"direction":      {"operation": "n000", "version": "v1", "direction": "sideways"},
		"too deep":       {"operation": "n000", "version": "v1", "depth": 9},
		"negative depth": {"operation": "n000", "version": "v1", "depth": -1},
		"environment":    {"operation": "n000", "version": "v1", "environment": "production"},
	} {
		if ask(t, s, "trace_calls", args, nil) == "" {
			t.Fatal("accepted", name)
		}
	}
	w := call(s, "explorer", "", "POST", "/mcp/demo/explore",
		`{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"trace_calls","arguments":{"operation":"n000","version":"v1"}}}`)
	if strings.Contains(w.Body.String(), "secret") {
		t.Fatal("answers carry no field or excerpt")
	}
}

// The page walks in the browser and Agents walk here. Both must show the same
// graph, so replay the page's own module over the same /api/graph answers.
func TestTraceMatchesPage(t *testing.T) {
	node, err := exec.LookPath("node")
	if err != nil {
		t.Skip("comparing with the page needs Node.js")
	}
	type query struct {
		Graph     int
		ID        string
		Version   string
		Direction string
		Depth     int
	}
	var input struct {
		Graphs  []json.RawMessage
		Queries []query
	}
	var got []traceView
	s, p := explorerFixture(t)
	add := func(cat impact.Catalog, queries ...query) {
		t.Helper()
		if err := persist(p.Sources[0], cat); err != nil {
			t.Fatal(err)
		}
		w := call(s, "analyst", "demo", "GET", "/api/graph?at="+url.QueryEscape(exploreAt), "")
		if w.Code != 200 {
			t.Fatal(w.Code, w.Body.String())
		}
		for _, q := range queries {
			q.Graph = len(input.Graphs)
			input.Queries = append(input.Queries, q)
			got = append(got, traceCalls(t, s, q.ID, q.Version, q.Direction, q.Depth))
		}
		input.Graphs = append(input.Graphs, w.Body.Bytes())
	}
	var demo impact.Catalog
	if err := readFile(demoPath, &demo); err != nil {
		t.Fatal(err)
	}
	add(demo, query{ID: "orders:GET /orders/{id}", Version: "2.1.0", Direction: "both", Depth: 3},
		query{ID: "sap:SD:Z_DEMO_ORDER", Version: "2026.12", Direction: "callers", Depth: 1})
	// Sparse graphs reach the depth limit, larger ones the node and link limits.
	random := rand.New(rand.NewPCG(32, 32))
	for _, shape := range [][2]int{{12, 16}, {40, 60}, {40, 1500}, {200, 2600}, {500, 700}, {500, 3000}} {
		pairs := make([][2]int, shape[1])
		for i := range pairs {
			pairs[i] = [2]int{random.IntN(shape[0]), random.IntN(shape[0])}
		}
		queries := []query{}
		for _, direction := range []string{"both", "callers", "callees"} {
			for _, depth := range []int{1, 2, 3, 8} {
				queries = append(queries, query{ID: fmt.Sprintf("n%03d", random.IntN(shape[0])), Version: "v1", Direction: direction, Depth: depth})
			}
		}
		add(pairCatalog(shape[0], pairs), queries...)
	}

	module, err := os.ReadFile("../../web/graph-model.js")
	if err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(t.TempDir(), "input.json")
	if err := persist(path, input); err != nil {
		t.Fatal(err)
	}
	cmd := exec.Command(node, "--input-type=module", "-", path)
	cmd.Stdin = strings.NewReader(string(module) + `
import { readFileSync } from 'node:fs';
const { Graphs, Queries } = JSON.parse(readFileSync(process.argv.at(-1), 'utf8'));
const models = Graphs.map(buildModel);
console.log(JSON.stringify(Queries.map(q => {
  const model = models[q.Graph];
  const v = walk(model, findOperation(model, q.ID, q.Version), q.Direction, q.Depth);
  const index = new Map(v.nodes.map((n, i) => [n.item, i]));
  return {
    nodes: v.nodes.map(({ item, level }) => ({ id: item.id, service: item.service, protocol: item.protocol,
      module: item.module, name: item.name, version: item.version, level })),
    links: v.links.map(l => ({ ...l, caller: index.get(l.caller), callee: index.get(l.callee) })),
    depthLimited: v.depthLimited, sizeLimited: v.sizeLimited
  };
})));`)
	var problems bytes.Buffer
	cmd.Stderr = &problems
	out, err := cmd.Output()
	var want []traceView
	if err != nil || json.Unmarshal(out, &want) != nil || len(want) != len(got) {
		t.Fatal(err, problems.String())
	}
	depth, size, cut := false, false, false
	for i, w := range want {
		g := got[i]
		depth, size, cut = depth || g.DepthLimited, size || len(g.Nodes) == 300, cut || len(g.Links) == 1000
		if !reflect.DeepEqual(g.Nodes, w.Nodes) || !reflect.DeepEqual(g.Links, w.Links) ||
			g.DepthLimited != w.DepthLimited || g.SizeLimited != w.SizeLimited {
			t.Fatalf("%+v: %d nodes, %d links; page has %d nodes, %d links", input.Queries[i], len(g.Nodes), len(g.Links), len(w.Nodes), len(w.Links))
		}
	}
	if !depth || !size || !cut {
		t.Fatal("the cases no longer reach every limit", depth, size, cut)
	}
}

// Exercise the walk independently of catalog decoding and graph construction.
func BenchmarkDenseWalk(b *testing.B) {
	nodes := make([]graphNode, walkNodes)
	links := make([]graphLink, 0, len(nodes)*len(nodes))
	for i := range nodes {
		for j := range nodes {
			links = append(links, graphLink{Caller: i, Callee: j})
		}
	}
	model := newCallModel(nodes, links)
	b.ReportAllocs()
	for b.Loop() {
		result := model.walk(0, "both", 3)
		if !result.SizeLimited || len(result.Links) != walkLinks {
			b.Fatal("missing link limit")
		}
	}
}

// At the exact limit retain encounter order. The first overflow promotes
// nearer links (including a late self-loop) without reordering ties.
func TestWalkOverflowOrder(t *testing.T) {
	const size = 34
	var links []graphLink
	for i := 1; i < size; i++ {
		links = append(links, graphLink{Caller: 0, Callee: i})
	}
	self := graphLink{Caller: 0, Callee: 0}
	links = append(links, self)
	for i := 1; len(links) <= walkLinks; i++ {
		for j := 1; j < size && len(links) <= walkLinks; j++ {
			links = append(links, graphLink{Caller: i, Callee: j})
		}
	}
	for _, extra := range []int{0, 1} {
		for _, n := range []int{walkLinks, walkLinks + 1} {
			model := newCallModel(make([]graphNode, size+extra), links[:n])
			got := model.walk(0, "callees", 1)
			want := links[:walkLinks]
			if n > walkLinks {
				want = append([]graphLink{self}, links[:size-1]...)
				want = append(want, links[size:walkLinks]...)
			}
			if got.SizeLimited != (n > walkLinks) || !reflect.DeepEqual(got.Links, want) {
				t.Fatalf("wrong cutoff or tie order at %d links, %d isolated nodes", n, extra)
			}
		}
	}
}

// The first omitted peer ends discovery, but links between visible nodes
// still belong to the result, even when encountered after the omitted one.
func TestWalkNodeOverflow(t *testing.T) {
	links := make([]graphLink, 0, walkNodes+1)
	for i := 1; i <= walkNodes; i++ {
		links = append(links, graphLink{Caller: 0, Callee: i})
	}
	links = append(links, graphLink{Caller: 1, Callee: 0})
	model := newCallModel(make([]graphNode, walkNodes+1), links)
	got := model.walk(0, "both", walkDepth)
	if !got.SizeLimited || got.DepthLimited || len(got.Nodes) != walkNodes ||
		len(got.Links) != walkNodes || got.Links[walkNodes-1].Caller != 1 {
		t.Fatal(got.SizeLimited, got.DepthLimited, len(got.Nodes), len(got.Links))
	}
}
