package site

import (
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"testing/fstest"
	"time"

	"bloodhound/internal/ai"
	"bloodhound/internal/impact"
)

const demoPath = "../../fixtures/go-demo/catalog.json"
const change = `{"operation":"sap:SD:Z_DEMO_ORDER","version":"2026.12","changes":[{"direction":"output","field":"ORDER.AMOUNT","kind":"semantic_change","before":"未稅","after":"含稅"}]}`
const answer = `{"explanation":"須重算","evidenceIds":["e1"],"verification":["比對總額"]}`

func fixture(t *testing.T, v ai.Provider) (*Server, Project) {
	t.Helper()
	dir := t.TempDir()
	data, err := os.ReadFile(demoPath)
	if err != nil {
		t.Fatal(err)
	}
	source := filepath.Join(dir, "catalog.json")
	if err := os.WriteFile(source, data, 0600); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PROXY_KEY", "proxy")
	t.Setenv("MCP_KEY", "agent")
	t.Setenv("PROVIDER_KEY", "outbound")
	p := Project{ID: "demo", Environments: []string{"demo"}, Readers: map[string]string{"owner": "admin", "analyst": "reader"}, Sources: []string{source}, MCPKeyEnv: "MCP_KEY"}
	if v.Mode != "" {
		p.Destinations = []Destination{{Mode: v.Mode, URL: v.URL, KeyEnv: v.KeyEnv, Alias: v.Alias, Project: v.Project}}
		p.Settings = Settings{DefaultMode: v.Mode, Providers: []ai.Provider{v}}
	}
	second := p
	second.ID = "second"
	second.MCPKeyEnv = ""
	cfg := filepath.Join(dir, "site.json")
	if err := persist(cfg, config{ProxyKeyEnv: "PROXY_KEY", Projects: []Project{p, second}}); err != nil {
		t.Fatal(err)
	}
	s, err := New(t.Context(), cfg, "", dir, fstest.MapFS{"index.html": &fstest.MapFile{Data: []byte("test")}})
	if err != nil {
		t.Fatal(err)
	}
	return s, p
}

func call(s *Server, user, project, method, path, body string) *httptest.ResponseRecorder {
	r := httptest.NewRequest(method, "http://127.0.0.1"+path, strings.NewReader(body))
	r.Header.Set("Content-Type", "application/json")
	r.Header.Set("Accept", "application/json, text/event-stream")
	if user != "" {
		r.Header.Set("Authorization", "Bearer proxy")
	}
	r.Header.Set("X-Bloodhound-User", user)
	r.Header.Set("X-Bloodhound-Project", project)
	if strings.HasPrefix(path, "/mcp/") {
		r.Header.Set("Authorization", "Bearer "+user)
	}
	w := httptest.NewRecorder()
	s.ServeHTTP(w, r)
	return w
}
func submit(t *testing.T, s *Server, body string) report {
	t.Helper()
	w := call(s, "analyst", "demo", "POST", "/api/reports", body)
	var r report
	if w.Code != 201 || json.Unmarshal(w.Body.Bytes(), &r) != nil || !validID.MatchString(r.ID) {
		t.Fatal(w.Code, w.Body.String())
	}
	return r
}

func TestMultiFieldHTTPAndSAP(t *testing.T) {
	s, _ := fixture(t, ai.Provider{})
	r := submit(t, s, change)
	if r.Stats != (impact.Stats{Services: 2, APIs: 2, Features: 2, Affected: 4, Unknown: 2, Excluded: 1}) {
		t.Fatal(r.Stats)
	}
	if r.AI.Status != "off" || len(r.Request.Versions["billing"]) != 1 || r.Request.Versions["billing"][0] != "1.4.0" {
		t.Fatal(r)
	}
	if !strings.Contains(r.Paths[1].Risk, "重複課稅") {
		t.Fatal(r.Paths)
	}
	multi := submit(t, s, strings.TrimSuffix(change, "]}")+`,{"direction":"output","kind":"semantic_change","field":"ORDER.CURRENCY","before":"USD","after":"TWD"}]}`)
	groups := 0
	for _, path := range multi.Paths {
		if len(path.Changes) > 1 {
			groups++
		}
	}
	if groups != 3 || multi.Stats.Features != 2 {
		t.Fatal(groups, multi.Stats)
	}
	candidate := submit(t, s, `{"versions":{"billing":["2.0.0"],"missing":["v1"]},`+change[1:])
	if candidate.Paths[1].Risk != "" || len(candidate.Gaps) != 1 || candidate.Paths[1].Hops[2].Version != "2.0.0" {
		t.Fatal(candidate)
	}
	for dir, name := range map[string]string{"input": "ORDER_ID", "tables": "ITEMS[].PRICE", "changing": "FLAGS"} {
		body := strings.Replace(strings.Replace(change, "output", dir, 1), "ORDER.AMOUNT", name, 1)
		if r := submit(t, s, body); r.Stats.Affected == 0 {
			t.Fatal(dir, r)
		}
	}
	enum := submit(t, s, `{"operation":"orders:GET /orders/{id}","version":"2.1.0","changes":[{"direction":"output","kind":"add_enum_value","field":"status","after":"NEW"}]}`)
	if enum.Stats.Excluded != 0 || enum.Stats.Features != 1 {
		t.Fatal(enum)
	}
}

func TestSiteAuthorizationAndRevocation(t *testing.T) {
	s, p := fixture(t, ai.Provider{})
	r := submit(t, s, change)
	path := "/api/reports/" + r.ID
	for _, tc := range []struct {
		user, project, method, path, body string
		want                              int
	}{
		{"", "demo", "GET", "/api/catalog", "", 401},
		{"analyst", "demo", "GET", "/api/settings", "", 403},
		{"owner", "demo", "PUT", "/api/settings", `{"providers":[{"mode":"llm","url":"https://other.invalid","keyEnv":"PROXY_KEY","model":"x"}]}`, 400},
		{"owner", "demo", "PUT", "/api/settings", `{"providers":[], "defaultMode":"off"}`, 200},
		{"analyst", "demo", "POST", "/api/reports", `{"mode":"llm",` + change[1:], 400},
		{"analyst", "demo", "GET", path, "", 200},
		{"owner", "demo", "GET", path, "", 404},
		{"analyst", "second", "GET", path, "", 404},
		{"proxy", "demo", "POST", "/mcp/demo", "{}", 401},
	} {
		w := call(s, tc.user, tc.project, tc.method, tc.path, tc.body)
		if w.Code != tc.want {
			t.Fatal(tc, w.Code, w.Body.String())
		}
	}
	var cat impact.Catalog
	if err := readFile(p.Sources[0], &cat); err != nil {
		t.Fatal(err)
	}
	cat.Edges[0].Excerpt = ""
	if err := persist(p.Sources[0], cat); err != nil {
		t.Fatal(err)
	}
	if w := call(s, "analyst", "demo", "GET", path, ""); w.Code != 404 || strings.Contains(w.Body.String(), "AMOUNT") {
		t.Fatal(w)
	}
}

func awaitStatus(t *testing.T, s *Server, id, want string) {
	t.Helper()
	var r report
	for limit := time.Now().Add(6 * time.Second); time.Now().Before(limit); time.Sleep(10 * time.Millisecond) {
		w := call(s, "analyst", "demo", "GET", "/api/reports/"+id, "")
		if w.Code != 200 || json.Unmarshal(w.Body.Bytes(), &r) != nil || strings.Contains(w.Body.String(), "mcpGrant") || strings.Contains(w.Body.String(), "PROVIDER_KEY") {
			t.Fatal(w.Code, w.Body.String())
		}
		if r.AI.Status == want {
			if r.Stats.Affected != 4 || (want == "ready") != (r.AI.Explanation != "") {
				t.Fatal(r)
			}
			return
		}
		if r.AI.Status != "queued" && r.AI.Status != "running" {
			break
		}
	}
	t.Fatalf("got %+v want %s", r.AI, want)
}
func tool(s *Server, id, grant string) string {
	data := fmt.Sprintf(`{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"read_impact_evidence","arguments":{"reportId":%q,"mcpGrant":%q,"evidenceId":"e1"}}}`, id, grant)
	return call(s, "agent", "demo", "POST", "/mcp/demo", data).Body.String()
}

func TestOutboundA2AAndScopedMCP(t *testing.T) {
	gate := make(chan *Server, 1)
	grants := make(chan string, 1)
	agent := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "POST" || r.URL.Path != "/message:send" || r.Header.Get("Authorization") != "Bearer outbound" {
			t.Error("wrong request")
			w.WriteHeader(400)
			return
		}
		var body struct {
			Message struct {
				MessageID string
				Parts     []struct {
					Data struct{ ReportID, MCPGrant string }
				}
			}
		}
		if json.NewDecoder(r.Body).Decode(&body) != nil || len(body.Message.Parts) != 1 {
			t.Error("missing packet")
			w.WriteHeader(400)
			return
		}
		packet := body.Message.Parts[0].Data
		s := <-gate
		if packet.ReportID != body.Message.MessageID || !validID.MatchString(packet.MCPGrant) {
			t.Error("invalid grant")
		}
		if got := tool(s, packet.ReportID, packet.MCPGrant); !strings.Contains(got, "OrderClient.java") {
			t.Error("no evidence", got)
		}
		if got := tool(s, packet.ReportID, randomID()); strings.Contains(got, "OrderClient.java") || !strings.Contains(got, "isError") {
			t.Error("wrong grant", got)
		}
		grants <- packet.MCPGrant
		fmt.Fprint(w, `{"message":{"role":"ROLE_AGENT","parts":[{"data":`+answer+`}]}}`)
	}))
	defer agent.Close()
	s, _ := fixture(t, ai.Provider{Mode: "a2a", URL: agent.URL, KeyEnv: "PROVIDER_KEY"})
	gate <- s
	r := submit(t, s, change)
	awaitStatus(t, s, r.ID, "ready")
	if got := tool(s, r.ID, <-grants); strings.Contains(got, "OrderClient.java") || !strings.Contains(got, "isError") {
		t.Error("expired grant", got)
	}
}

func TestDirectAndCorgi(t *testing.T) {
	for _, mode := range []string{"llm", "corgi", "invalid", "rejected"} {
		t.Run(mode, func(t *testing.T) {
			var posts atomic.Int32
			backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.Method == "POST" {
					posts.Add(1)
				}
				switch r.URL.Path {
				case "/v1/chat/completions":
					content := answer
					if mode == "invalid" {
						content = strings.ReplaceAll(answer, "e1", "bad-id")
					}
					fmt.Fprintf(w, `{"choices":[{"message":{"content":%q}}]}`, content)
				case "/v1/projects/demo/agents/review":
					fmt.Fprintf(w, `{"alias":"review","status":"available","a2aHttpUrl":"http://%s/v1/projects/demo/agents/review/http","businessContractSchema":{"type":"object"}}`, r.Host)
				case "/v1/projects/demo/agents/review/http/v1/message:send":
					if mode == "rejected" {
						fmt.Fprint(w, `{"task":{"id":"t1","status":{"state":"TASK_STATE_REJECTED"}}}`)
						return
					}
					fmt.Fprint(w, `{"task":{"id":"t1","status":{"state":"TASK_STATE_COMPLETED"},"artifacts":[{"parts":[{"data":`+answer+`}]}]}}`)
				default:
					t.Error("unexpected route", r.URL.Path)
					w.WriteHeader(404)
				}
			}))
			defer backend.Close()
			v := ai.Provider{Mode: "llm", Model: "demo", URL: backend.URL, KeyEnv: "PROVIDER_KEY"}
			if mode == "corgi" || mode == "rejected" {
				v.Mode = "corgi"
				v.Project = "demo"
				v.Alias = "review"
			}
			s, _ := fixture(t, v)
			r := submit(t, s, change)
			want := "ready"
			if mode == "invalid" || mode == "rejected" {
				want = mode
			}
			awaitStatus(t, s, r.ID, want)
			if posts.Load() != 1 {
				t.Fatal(posts.Load())
			}
		})
	}
}

func TestRestartDoesNotResubmit(t *testing.T) {
	var posts atomic.Int32
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "GET" || r.URL.Path != "/tasks/known" {
			posts.Add(1)
			w.WriteHeader(400)
			return
		}
		fmt.Fprint(w, `{"id":"known","status":{"state":"TASK_STATE_COMPLETED"},"artifacts":[{"parts":[{"data":`+answer+`}]}]}`)
	}))
	defer backend.Close()
	v := ai.Provider{Mode: "a2a", URL: backend.URL}
	s, _ := fixture(t, v)
	r := submit(t, s, `{"mode":"off",`+change[1:])
	r.Request.Mode = "a2a"
	r.AI.Status = "running"
	rec := record{User: "analyst", Project: "demo", Provider: v, Report: r}
	if err := persist(s.path("demo", r.ID), rec); err != nil {
		t.Fatal(err)
	}
	second := randomID()
	rec.Report.ID = second
	rec.Task = "known"
	if err := persist(s.path("demo", second), rec); err != nil {
		t.Fatal(err)
	}
	restored, err := New(t.Context(), s.cfg, "", s.dir, nil)
	if err != nil {
		t.Fatal(err)
	}
	awaitStatus(t, restored, r.ID, "uncertain")
	awaitStatus(t, restored, second, "ready")
	if posts.Load() != 0 {
		t.Fatal("resubmitted work")
	}
}

func TestConditionalReportAlwaysRechecksEvidence(t *testing.T) {
	s, p := fixture(t, ai.Provider{})
	created := call(s, "analyst", "demo", "POST", "/api/reports", change)
	var r report
	tag := created.Header().Get("ETag")
	if created.Code != 201 || tag == "" || json.Unmarshal(created.Body.Bytes(), &r) != nil {
		t.Fatal("missing report validator", created.Code, tag)
	}
	get := func(user string) *httptest.ResponseRecorder {
		req := httptest.NewRequest("GET", "/api/reports/"+r.ID, nil)
		req.Header.Set("Authorization", "Bearer proxy")
		req.Header.Set("X-Bloodhound-User", user)
		req.Header.Set("X-Bloodhound-Project", p.ID)
		req.Header.Set("If-None-Match", tag)
		w := httptest.NewRecorder()
		s.ServeHTTP(w, req)
		return w
	}
	if w := get("analyst"); w.Code != 304 || w.Body.Len() != 0 || w.Header().Get("Cache-Control") != "no-store" {
		t.Fatal(w)
	}
	if w := get("owner"); w.Code != 404 || w.Header().Get("ETag") != "" {
		t.Fatal(w)
	}
	path := s.path(p.ID, r.ID)
	var rec record
	if err := readFile(path, &rec); err != nil {
		t.Fatal(err)
	}
	rec.Report.AI.Status = "failed"
	if err := persist(path, rec); err != nil {
		t.Fatal(err)
	}
	w := get("analyst")
	if w.Code != 200 || w.Header().Get("ETag") == tag || !strings.Contains(w.Body.String(), "failed") {
		t.Fatal(w)
	}
	tag = w.Header().Get("ETag")
	if err := persist(p.Sources[0], impact.Catalog{}); err != nil {
		t.Fatal(err)
	}
	if w := get("analyst"); w.Code != 404 || w.Header().Get("ETag") != "" {
		t.Fatal(w)
	}
}
