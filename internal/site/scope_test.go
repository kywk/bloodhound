package site

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"testing"
	"time"

	"bloodhound/internal/ai"
	"bloodhound/internal/impact"
)

func TestTimeWindowParallelVersionsAndMissingIndex(t *testing.T) {
	s, p := fixture(t, ai.Provider{})
	split := time.Date(2026, 6, 1, 0, 0, 0, 0, time.UTC)
	old := impact.Operation{ID: "summary", Name: "GET /summary", Version: "v1", Service: "summary", Protocol: "http", End: &split}
	current := old
	current.Version = "v2"
	current.Start = &split
	current.End = nil
	op := impact.Operation{ID: "catalog", Name: "GET /catalog", Version: "v1", Service: "catalog", Protocol: "http",
		Fields: []impact.Field{{Direction: "output", Path: "location", Type: "string"}}}
	edge := impact.Edge{From: "catalog", Upstream: "v1", To: "summary", Version: "v1", Field: "location", Direction: "output",
		Target: "region", Use: "forward", Source: impact.Source{File: "Summary.java", Line: 5}}
	projection := edge
	projection.Version = "v2"
	projection.Use = "ignore"
	projection.Target = ""
	projection.Complete = true
	catalog := impact.Catalog{Operations: []impact.Operation{op, old, current}, Edges: []impact.Edge{edge, projection}}
	if err := persist(p.Sources[0], catalog); err != nil {
		t.Fatal(err)
	}
	const body = `"operation":"catalog","version":"v1","changes":[{"field":"location","direction":"output","kind":"remove"}]}`
	first := submit(t, s, `{"at":"2026-05-31T23:59:59Z",`+body)
	second := submit(t, s, `{"at":"2026-06-01T00:00:00Z",`+body)
	both := submit(t, s, `{"versions":{"summary":["v1","v2"],"archive":["v3"]},`+body)
	if first.Stats.Affected != 1 || second.Stats.Excluded != 1 || second.Stats.Affected != 0 || both.Stats.Affected != 1 || both.Stats.Excluded != 1 || len(both.Gaps) != 1 {
		t.Fatal(first, second, both)
	}
	for _, r := range []report{first, second, both} {
		w := call(s, "analyst", "demo", "GET", "/api/reports/"+r.ID, "")
		var reopened report
		if w.Code != 200 || json.Unmarshal(w.Body.Bytes(), &reopened) != nil || reopened.Stats != r.Stats {
			t.Fatal(w)
		}
	}
}

func TestSettingsAllowlistAndAdminProbe(t *testing.T) {
	llm := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "GET" || r.URL.Path != "/v1/models" || r.Header.Get("Authorization") != "Bearer outbound" {
			t.Error("wrong connection probe")
		}
		w.Write([]byte(`{"data":[{"id":"test"}]}`))
	}))
	defer llm.Close()
	v := ai.Provider{URL: llm.URL, Mode: "llm", KeyEnv: "PROVIDER_KEY", Model: "test"}
	s, p := fixture(t, v)
	data, _ := json.Marshal(v)
	if w := call(s, "owner", "demo", "POST", "/api/settings/test", string(data)); w.Code != 200 {
		t.Fatal(w)
	}
	data, _ = json.Marshal(p.Settings)
	if w := call(s, "owner", "demo", "PUT", "/api/settings", string(data)); w.Code != 200 || strings.Contains(w.Body.String(), "outbound") {
		t.Fatal(w)
	}
	if w := call(s, "analyst", "demo", "GET", "/api/catalog?query=AMOUNT", ""); w.Code != 200 || strings.Contains(w.Body.String(), "PROVIDER_KEY") || !strings.Contains(w.Body.String(), "llm") {
		t.Fatal(w)
	}
}

func TestExampleConfig(t *testing.T) {
	var cfg config
	if err := readFile("../../docs/examples/site.example.json", &cfg); err != nil {
		t.Fatal(err)
	}
	p := cfg.Projects[0]
	if p.Explorer == nil || p.Readers[p.Explorer.User] == "" || !cfg.explorersIsolated() {
		t.Fatal("the example explorer needs its own key and an existing reader")
	}
	for _, d := range p.Destinations {
		v := ai.Provider{URL: d.URL, KeyEnv: d.KeyEnv, Mode: d.Mode, Project: d.Project, Alias: d.Alias, Model: "example"}
		if _, err := p.authorize(v); err != nil {
			t.Fatal(err)
		}
		if d.Mode == "corgi" {
			v.Alias = "other"
			if _, err := p.authorize(v); err == nil {
				t.Fatal("allowed a different agent")
			}
		}
	}
	if _, err := os.Stat("../../" + p.Sources[0]); err != nil {
		t.Fatal(err)
	}
}
