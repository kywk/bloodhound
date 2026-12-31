package site

import (
	"encoding/json"
	"maps"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"bloodhound/internal/ai"
	"bloodhound/internal/message"
)

// The pages, the static demo and their translations are checked against this file.
func TestSharedMessageList(t *testing.T) {
	var shared struct{ Server map[string]string }
	if err := readFile("../../tests/server-messages.json", &shared); err != nil {
		t.Fatal(err)
	}
	defined := message.All()
	if maps.Equal(shared.Server, defined) {
		return
	}
	want, _ := json.MarshalIndent(defined, "    ", "  ")
	t.Fatalf("replace \"server\" in tests/server-messages.json with:\n%s", want)
}

func expectError(t *testing.T, w *httptest.ResponseRecorder, status int, code string) {
	t.Helper()
	var body map[string]any
	if w.Code != status || json.Unmarshal(w.Body.Bytes(), &body) != nil || body["code"] != code || body["error"] != message.All()[code] {
		t.Fatalf("want %d %s: %d %s", status, code, w.Code, w.Body)
	}
}

func TestErrorsCarryCodes(t *testing.T) {
	s, _ := fixture(t, ai.Provider{})
	provider := func(mode, url string) string {
		return `{"mode":"` + mode + `","url":"` + url + `","model":"","keyEnv":"","project":"","alias":"","timeout":0}`
	}
	for _, tc := range []struct {
		user, method, path, body string
		status                   int
		code                     string
	}{
		{"", "GET", "/api/catalog", "", 401, "sign_in_required"},
		{"stranger", "GET", "/api/catalog", "", 401, "sign_in_required"},
		{"analyst", "GET", "/api/settings", "", 403, "admin_required"},
		{"analyst", "GET", "/api/reports/" + strings.Repeat("0", 32), "", 404, "report_not_found"},
		{"analyst", "GET", "/api/reports/other", "", 404, "report_not_found"},
		{"analyst", "GET", "/api/catalog?versions=x", "", 400, "versions_invalid"},
		{"analyst", "GET", "/api/catalog?versions=%7B%22a%22%3A%5B%5D%7D", "", 400, "versions_incomplete"},
		{"analyst", "GET", "/api/graph?environment=other", "", 400, "scope_invalid"},
		{"analyst", "GET", "/api/graph/internals", "", 400, "internals_query_incomplete"},
		{"analyst", "POST", "/api/reports", "{", 400, "case_invalid"},
		{"analyst", "POST", "/api/reports", `{"mode":"llm"}`, 400, "ai_mode_unavailable"},
		{"analyst", "POST", "/api/reports", `{"operation":"x","version":"1","changes":[{"kind":"add"}]}`, 400, "direction_required"},
		{"owner", "POST", "/api/settings/test", "{", 400, "connection_invalid"},
		{"owner", "POST", "/api/settings/test", provider("llm", "https://other.invalid"), 400, "destination_not_allowed"},
		{"owner", "PUT", "/api/settings", "[]", 400, "settings_invalid"},
		{"owner", "PUT", "/api/settings", `{"defaultMode":"llm"}`, 400, "default_mode_disabled"},
		{"wrong", "POST", "/mcp/demo", "{}", 401, "agent_key_required"},
		{"wrong", "POST", "/mcp/demo/explore", "{}", 401, "explorer_key_required"},
	} {
		expectError(t, call(s, tc.user, "demo", tc.method, tc.path, tc.body), tc.status, tc.code)
	}
}

func TestConnectionTestCarriesCode(t *testing.T) {
	agent := httptest.NewServer(nil)
	defer agent.Close()
	s, p := fixture(t, ai.Provider{Mode: "llm", URL: agent.URL, Model: "m"})
	body, _ := json.Marshal(p.Settings.Providers[0])
	expectError(t, call(s, "owner", "demo", "POST", "/api/settings/test", string(body)), 502, "model_list_missing")
	agent.Close()
	expectError(t, call(s, "owner", "demo", "POST", "/api/settings/test", string(body)), 502, "connection_failed")
}

func TestGapsCarryCodes(t *testing.T) {
	s, p := fixture(t, ai.Provider{})
	var answer message.List
	w := call(s, "analyst", "demo", "GET", "/api/catalog?versions=%7B%22gone%22%3A%5B%22v9%22%5D%7D", "")
	if json.Unmarshal(w.Body.Bytes(), &answer) != nil || len(answer.Gaps) != 1 || answer.Gaps[0] != "選定版本 gone@v9 缺少可用證據" {
		t.Fatal(w.Body)
	}
	note := answer.GapCodes[0]
	if note.Code != "gap_version_without_evidence" || note.Params["service"] != "gone" || note.Params["version"] != "v9" {
		t.Fatal(note)
	}

	// An adapter names its own gaps. Older adapters send sentences only.
	reply := filepath.Join(t.TempDir(), "reply.json")
	p.Adapter = []string{"cat", reply}
	if err := persist(s.cfg, config{ProxyKeyEnv: "PROXY_KEY", Projects: []Project{p}}); err != nil {
		t.Fatal(err)
	}
	for body, code := range map[string]string{
		`{"operations":[],"edges":[],"gaps":["甲"],"gapCodes":[{"code":"gap_entity_limit"}]}`: "gap_entity_limit",
		`{"operations":[],"edges":[],"gaps":["甲"]}`:                                          "",
	} {
		if err := os.WriteFile(reply, []byte(body), 0600); err != nil {
			t.Fatal(err)
		}
		var answer message.List
		w := call(s, "analyst", "demo", "GET", "/api/graph", "")
		if json.Unmarshal(w.Body.Bytes(), &answer) != nil || len(answer.Gaps) != 1 || answer.Gaps[0] != "甲" || answer.GapCodes[0].Code != code {
			t.Fatal(w.Body)
		}
	}
	if err := os.WriteFile(reply, []byte(`{"state":"unavailable","gaps":["乙"],"gapCodes":[{"code":"internals_index_missing"}]}`), 0600); err != nil {
		t.Fatal(err)
	}
	if g := readInternals(t, s, internalsPath); g.Gaps[0] != "乙" || g.GapCodes[0].Code != "internals_index_missing" {
		t.Fatal(g)
	}
}

// Reports from before the codes hold sentences only. They must open unchanged.
func TestReportWithoutCodesStillOpens(t *testing.T) {
	s, _ := fixture(t, ai.Provider{})
	id := submit(t, s, change).ID
	path := s.path("demo", id)
	var stored map[string]any
	if err := readFile(path, &stored); err != nil {
		t.Fatal(err)
	}
	old := stored["Report"].(map[string]any)
	coded, _ := json.Marshal(old)
	var strip func(any)
	strip = func(v any) {
		switch v := v.(type) {
		case map[string]any:
			for _, name := range []string{"reasonCode", "reasonParams", "riskCode", "riskParams", "useCode", "gapCodes"} {
				delete(v, name)
			}
			for _, item := range v {
				strip(item)
			}
		case []any:
			for _, item := range v {
				strip(item)
			}
		}
	}
	strip(old)
	plain, _ := json.Marshal(old)
	if string(plain) == string(coded) {
		t.Fatal("the new report has no codes")
	}
	if err := persist(path, stored); err != nil {
		t.Fatal(err)
	}
	w := call(s, "analyst", "demo", "GET", "/api/reports/"+id, "")
	var opened any
	if w.Code != 200 || json.Unmarshal(w.Body.Bytes(), &opened) != nil {
		t.Fatal(w.Code, w.Body)
	}
	if got, _ := json.Marshal(opened); string(got) != string(plain) {
		t.Fatalf("content changed:\n%s\n%s", got, plain)
	}

	// The comparison still notices a changed sentence.
	old["paths"].([]any)[1].(map[string]any)["reason"] = "改過"
	if err := persist(path, stored); err != nil {
		t.Fatal(err)
	}
	expectError(t, call(s, "analyst", "demo", "GET", "/api/reports/"+id, ""), 404, "report_not_found")
}

func TestPacketHasNoCodes(t *testing.T) {
	s, _ := fixture(t, ai.Provider{})
	var rec record
	if err := readFile(s.path("demo", submit(t, s, change).ID), &rec); err != nil {
		t.Fatal(err)
	}
	if rec.Report.Paths[0].ReasonCode == "" {
		t.Fatal("codes were not stored")
	}
	if b := string(rec.packet()); strings.Contains(b, "Code") || strings.Contains(b, "Params") || !strings.Contains(b, `"use":"衍生計算"`) {
		t.Fatal(b)
	}
}
