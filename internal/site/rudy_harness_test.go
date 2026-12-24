// RU-21 黑箱驗收：只使用 site.New 與 HTTP 入口，三種管道由 Rudy 的 rudytest 提供。
// 預期值取自 Rudy docs/tracking/p6.md「RU-21 切換約定」與驗收矩陣 A02、A10、A16、A17、A23。
// 只用合成資料。
package site_test

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"io/fs"
	"log"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"net/http/httputil"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/kywk/rudy"
	"github.com/kywk/rudy/rudytest"

	"bloodhound/internal/site"
)

const (
	catalogFile = "../../fixtures/go-demo/catalog.json"
	// answer 是三種管道共用的合成判讀。
	answer   = `{"explanation":"須重算","evidenceIds":["e1"],"verification":["比對總額"]}`
	modelKey = "rudytest-credential" // rudytest 只接受這個合成值。
	proxyKey = "synthetic-proxy-secret-7f3a"
	agentKey = "synthetic-agent-secret-9c1d"
	keyEnv   = "RUDY_KEY"
	project  = "demo"
)

const changeBody = `"operation":"sap:SD:Z_DEMO_ORDER","version":"2026.12","changes":[{"direction":"output","field":"ORDER.AMOUNT","kind":"semantic_change","before":"未稅","after":"含稅"}]}`

var channels = []string{"llm", "a2a", "corgi"}

type obj = map[string]any

// mocks 是一組三管道模擬服務。
type mocks struct {
	llm   *rudytest.Model
	a2a   *rudytest.Agent
	corgi *rudytest.Corgi
}

func newMocks(t *testing.T) mocks {
	t.Helper()
	m := mocks{rudytest.NewModel(t, rudy.ChatCompletions), rudytest.NewAgent(t, rudy.A2AHTTPJSON), rudytest.NewCorgi(t)}
	m.corgi.SetInputContract(json.RawMessage(`{"type":"object"}`))
	return m
}

func (m mocks) server(mode string) *rudytest.Server {
	switch mode {
	case "llm":
		return m.llm.Server
	case "a2a":
		return m.a2a.Server
	}
	return m.corgi.Server
}

// submitOp 是各管道中唯一會產生工作（推論或任務）的操作。
func submitOp(mode string) rudytest.Operation {
	if mode == "llm" {
		return rudytest.Inference
	}
	return rudytest.Send
}

// work 是該管道收到的工作次數，含串流送件。
func (m mocks) work(mode string) int {
	s := m.server(mode)
	if mode == "llm" {
		return s.Count(rudytest.Inference)
	}
	return s.Count(rudytest.Send) + s.Count(rudytest.Stream)
}

func (m mocks) total(mode string) int { return len(m.server(mode).Requests()) }

// provider 是既有設定格式的來源。模型網址不含 /v1，Agent 網址為介面基底。
func (m mocks) provider(mode string) obj {
	v := obj{"mode": mode, "url": "", "model": "", "keyEnv": keyEnv, "project": "", "alias": "", "timeout": 0}
	switch mode {
	case "llm":
		s := m.llm.Source()
		v["url"], v["model"] = strings.TrimSuffix(s.Endpoint, "/v1"), s.Model
	case "a2a":
		v["url"] = m.a2a.Source().Endpoint
	case "corgi":
		s := m.corgi.Source()
		v["url"], v["project"], v["alias"] = s.Endpoint, s.Corgi.ProjectID, s.Corgi.Alias
	}
	return v
}

func (m mocks) providers() []obj {
	return []obj{m.provider("llm"), m.provider("a2a"), m.provider("corgi")}
}

// reply 排定指定管道下一次工作的成果。Agent 與 Corgi 在前 working 次查件仍為執行中。
func (m mocks) reply(mode, out string, working int) {
	task := rudytest.TaskReply{Working: working, Data: json.RawMessage(out)}
	switch mode {
	case "llm":
		m.llm.Reply(rudytest.ModelReply{Text: out})
	case "a2a":
		m.a2a.Reply(task)
	case "corgi":
		m.corgi.Reply(rudytest.CorgiReply{TaskReply: task})
	}
}

// harness 是一個合成站點。
type harness struct {
	t         *testing.T
	dir, cfg  string
	catalog   string
	handler   *site.Server
	stop      context.CancelFunc
	responses *bytes.Buffer
}

// destination 由來源設定推得同一份核准清單。
func destination(v obj) obj {
	return obj{"mode": v["mode"], "url": v["url"], "keyEnv": v["keyEnv"], "project": v["project"], "alias": v["alias"], "private": false}
}

// newSite 建立站點並啟動。providers 全部啟用，extra 只列入核准清單。
func newSite(t *testing.T, providers []obj, extra ...obj) *harness {
	t.Helper()
	h := prepareSite(t, providers, extra...)
	h.start()
	return h
}

// prepareSite 寫入設定但不啟動，供先植入紀錄。
func prepareSite(t *testing.T, providers []obj, extra ...obj) *harness {
	t.Helper()
	t.Setenv("PROXY_KEY", proxyKey)
	t.Setenv("MCP_KEY", agentKey)
	t.Setenv(keyEnv, modelKey)
	h := &harness{t: t, dir: t.TempDir(), responses: new(bytes.Buffer)}
	data, err := os.ReadFile(catalogFile)
	if err != nil {
		t.Fatal(err)
	}
	h.catalog = filepath.Join(h.dir, "catalog.json")
	h.write(h.catalog, data)
	h.cfg = filepath.Join(h.dir, "site.json")
	h.configure(providers, extra...)
	// 背景工作可能仍在寫檔，先取消並稍候，再讓 TempDir 清除。
	t.Cleanup(func() {
		if h.stop != nil {
			h.stop()
			time.Sleep(200 * time.Millisecond)
		}
	})
	return h
}

func (h *harness) write(path string, data []byte) {
	h.t.Helper()
	if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
		h.t.Fatal(err)
	}
	// 以改名換檔，避免背景工作讀到寫一半的內容。
	if err := os.WriteFile(path+".tmp", data, 0600); err != nil {
		h.t.Fatal(err)
	}
	if err := os.Rename(path+".tmp", path); err != nil {
		h.t.Fatal(err)
	}
}

func (h *harness) writeJSON(path string, v any) {
	h.t.Helper()
	data, err := json.Marshal(v)
	if err != nil {
		h.t.Fatal(err)
	}
	h.write(path, data)
}

// configure 重寫站點設定檔。
func (h *harness) configure(providers []obj, extra ...obj) {
	h.t.Helper()
	destinations := []obj{}
	for _, v := range providers {
		destinations = append(destinations, destination(v))
	}
	for _, v := range extra {
		destinations = append(destinations, destination(v))
	}
	mode := "off"
	if len(providers) == 1 {
		mode = providers[0]["mode"].(string)
	}
	if providers == nil {
		providers = []obj{}
	}
	p := obj{"id": project, "environments": []string{"demo"}, "readers": obj{"owner": "admin", "analyst": "reader"},
		"sources": []string{h.catalog}, "mcpKeyEnv": "MCP_KEY", "destinations": destinations,
		"settings": obj{"defaultMode": mode, "providers": providers}}
	h.writeJSON(h.cfg, obj{"proxyKeyEnv": "PROXY_KEY", "projects": []obj{p}})
}

// writeDestinations 以指定的核准清單重寫設定，不啟用任何管道。
func (h *harness) writeDestinations(destinations ...obj) {
	h.t.Helper()
	p := obj{"id": project, "environments": []string{"demo"}, "readers": obj{"owner": "admin", "analyst": "reader"},
		"sources": []string{h.catalog}, "destinations": destinations}
	h.writeJSON(h.cfg, obj{"proxyKeyEnv": "PROXY_KEY", "projects": []obj{p}})
}

// start 啟動服務。已啟動時先停止原服務，模擬重啟。
func (h *harness) start() {
	h.t.Helper()
	h.halt()
	ctx, cancel := context.WithCancel(context.Background())
	var assets fs.FS
	s, err := site.New(ctx, h.cfg, "", h.dir, assets)
	if err != nil {
		cancel()
		h.t.Fatal(err)
	}
	h.handler, h.stop = s, cancel
}

// halt 停止服務並等待背景工作收尾。
func (h *harness) halt() {
	if h.stop != nil {
		h.stop()
		h.stop = nil
		time.Sleep(200 * time.Millisecond)
	}
}

func (h *harness) call(user, method, path, body string) *httptest.ResponseRecorder {
	h.t.Helper()
	r := httptest.NewRequest(method, "http://127.0.0.1"+path, strings.NewReader(body))
	r.Header.Set("Content-Type", "application/json")
	r.Header.Set("Accept", "application/json, text/event-stream")
	r.Header.Set("Authorization", "Bearer "+proxyKey)
	r.Header.Set("X-Bloodhound-User", user)
	r.Header.Set("X-Bloodhound-Project", project)
	if strings.HasPrefix(path, "/mcp/") {
		r.Header.Set("Authorization", "Bearer "+user)
	}
	w := httptest.NewRecorder()
	h.handler.ServeHTTP(w, r)
	h.responses.Write(w.Body.Bytes())
	return w
}

type assessment struct {
	Status       string   `json:"status"`
	Explanation  string   `json:"explanation"`
	EvidenceIDs  []string `json:"evidenceIds"`
	Verification []string `json:"verification"`
}

type report struct {
	ID    string          `json:"id"`
	AI    assessment      `json:"ai"`
	Stats obj             `json:"stats"`
	Paths json.RawMessage `json:"paths"`
	Evid  json.RawMessage `json:"evidence"`
	Gaps  json.RawMessage `json:"gaps"`
}

func (h *harness) submit(mode string) report {
	h.t.Helper()
	w := h.call("analyst", "POST", "/api/reports", `{"mode":"`+mode+`",`+changeBody)
	var r report
	if w.Code != 201 || json.Unmarshal(w.Body.Bytes(), &r) != nil || r.ID == "" {
		h.t.Fatalf("POST /api/reports %s: %d %s", mode, w.Code, w.Body.String())
	}
	return r
}

func (h *harness) get(id string) report {
	h.t.Helper()
	w := h.call("analyst", "GET", "/api/reports/"+id, "")
	var r report
	if w.Code != 200 || json.Unmarshal(w.Body.Bytes(), &r) != nil {
		h.t.Fatalf("GET report: %d %s", w.Code, w.Body.String())
	}
	return r
}

func pending(status string) bool { return status == "queued" || status == "running" }

// finish 等待判讀離開 queued 與 running。
func (h *harness) finish(id string) report {
	h.t.Helper()
	deadline := time.Now().Add(20 * time.Second)
	for {
		r := h.get(id)
		if !pending(r.AI.Status) {
			return r
		}
		if time.Now().After(deadline) {
			h.t.Fatalf("判讀未結束：%+v", r.AI)
		}
		time.Sleep(20 * time.Millisecond)
	}
}

// expect 核對結束狀態在允許清單內，且只有 ready 帶有判讀內容。
func (h *harness) expect(r report, allowed ...string) {
	h.t.Helper()
	for _, want := range allowed {
		if r.AI.Status == want {
			if (want == "ready") != (r.AI.Explanation != "") {
				h.t.Fatalf("狀態與內容不一致：%+v", r.AI)
			}
			return
		}
	}
	h.t.Fatalf("狀態 %q，預期 %v（%+v）", r.AI.Status, allowed, r.AI)
}

func (h *harness) recordPath(id string) string {
	return filepath.Join(h.dir, project, "reports", id+".json")
}

// record 讀取保存的紀錄。撤權後公開入口回 404，只能由此核對沒有採用成果。
func (h *harness) record(id string) obj {
	h.t.Helper()
	var v obj
	data, err := os.ReadFile(h.recordPath(id))
	if err != nil || json.Unmarshal(data, &v) != nil {
		h.t.Fatal("無法讀取紀錄", err)
	}
	return v
}

func (h *harness) recordStatus(id string) string {
	h.t.Helper()
	report, _ := h.record(id)["Report"].(obj)
	ai, _ := report["ai"].(obj)
	status, _ := ai["status"].(string)
	return status
}

func (h *harness) finishRecord(id string) string {
	h.t.Helper()
	deadline := time.Now().Add(20 * time.Second)
	for pending(h.recordStatus(id)) {
		if time.Now().After(deadline) {
			h.t.Fatal("紀錄未結束", h.recordStatus(id))
		}
		time.Sleep(20 * time.Millisecond)
	}
	return h.recordStatus(id)
}

// notAdopted 核對成果沒有寫入紀錄。
func (h *harness) notAdopted(id string) {
	h.t.Helper()
	data, err := os.ReadFile(h.recordPath(id))
	if err != nil {
		h.t.Fatal(err)
	}
	if bytes.Contains(data, []byte("須重算")) {
		h.t.Fatal("未採用的成果寫入了紀錄")
	}
}

func eventually(t *testing.T, what string, ok func() bool) {
	t.Helper()
	deadline := time.Now().Add(15 * time.Second)
	for !ok() {
		if time.Now().After(deadline) {
			t.Fatal("逾時未發生：" + what)
		}
		time.Sleep(5 * time.Millisecond)
	}
}

// tool 透過 /mcp/{project} 讀取單一證據。
func (h *harness) tool(id, grant string) string {
	h.t.Helper()
	data, _ := json.Marshal(obj{"jsonrpc": "2.0", "id": 1, "method": "tools/call",
		"params": obj{"name": "read_impact_evidence", "arguments": obj{"reportId": id, "mcpGrant": grant, "evidenceId": "e1"}}})
	return h.call(agentKey, "POST", "/mcp/"+project, string(data)).Body.String()
}

// sent 在送件本文中找出指定欄位的字串值。
func sent(body []byte, key string) string {
	var v any
	if json.Unmarshal(body, &v) != nil {
		return ""
	}
	var find func(any) string
	find = func(v any) string {
		switch v := v.(type) {
		case obj:
			if s, ok := v[key].(string); ok {
				return s
			}
			for _, child := range v {
				if s := find(child); s != "" {
					return s
				}
			}
		case []any:
			for _, child := range v {
				if s := find(child); s != "" {
					return s
				}
			}
		}
		return ""
	}
	return find(v)
}

// gatewayTask 不經 Bloodhound，直接在模擬服務建立一個任務，用來模擬舊版已送出的工作。
func (m mocks) gatewayTask(t *testing.T, mode, messageID string) string {
	t.Helper()
	var endpoint string
	switch mode {
	case "a2a":
		endpoint = m.a2a.Source().Endpoint + "/message:send"
	case "corgi":
		endpoint = m.corgi.Source().Endpoint + "/v1/projects/project-1/agents/summary/http/v1/message:send"
	}
	body, _ := json.Marshal(obj{"message": obj{"role": "ROLE_USER", "messageId": messageID,
		"parts": []obj{{"data": obj{"reportId": messageID}}}}, "configuration": obj{"returnImmediately": true}})
	req, err := http.NewRequest("POST", endpoint, bytes.NewReader(body))
	if err != nil {
		t.Fatal(err)
	}
	req.Header.Set("Authorization", "Bearer "+modelKey)
	req.Header.Set("Content-Type", "application/a2a+json")
	req.Header.Set("A2A-Version", "1.0")
	res, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	raw, _ := io.ReadAll(res.Body)
	if res.StatusCode != 200 {
		t.Fatalf("建立合成任務：%d %s", res.StatusCode, raw)
	}
	var ids []string
	if mode == "a2a" {
		ids = m.a2a.TaskIDs()
	} else {
		ids = m.corgi.TaskIDs()
	}
	return ids[len(ids)-1]
}

// legacy 寫入切換前格式的紀錄：只有 User、Project、Task、Grant、Visible、Provider、Report。
func (h *harness) legacy(provider obj, status, task string) string {
	h.t.Helper()
	r := h.submit("off")
	rec := h.record(r.ID)
	report := rec["Report"].(obj)
	report["request"].(obj)["mode"] = provider["mode"]
	report["ai"] = obj{"status": status}
	h.writeJSON(h.recordPath(r.ID), obj{"User": "analyst", "Project": project, "Task": task, "Grant": "",
		"Visible": rec["Visible"], "Provider": provider, "Report": report})
	return r.ID
}

// forward 是模擬服務前的代理，gate 非 nil 時在指定時機停住。
type gate struct {
	arrived chan struct{}
	release chan struct{}
	once    sync.Once
}

func (g *gate) open() { g.once.Do(func() { close(g.release) }) }

func (g *gate) hold(ctx context.Context) {
	select {
	case g.arrived <- struct{}{}:
	default:
	}
	select {
	case <-g.release:
	case <-ctx.Done():
	}
}

// gatedModel 回傳改經代理的模型來源。after 為 true 時，模型服務處理完畢後才停住回覆。
func gatedModel(t *testing.T, m mocks, after bool) (obj, *gate) {
	t.Helper()
	v := m.provider("llm")
	target, err := url.Parse(v["url"].(string))
	if err != nil {
		t.Fatal(err)
	}
	g := &gate{arrived: make(chan struct{}, 16), release: make(chan struct{})}
	proxy := httputil.NewSingleHostReverseProxy(target)
	director := proxy.Director
	proxy.Director = func(r *http.Request) { director(r); r.Host = target.Host }
	if after {
		proxy.ModifyResponse = func(res *http.Response) error { g.hold(res.Request.Context()); return nil }
	}
	front := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if !after && r.Method == http.MethodPost {
			g.hold(r.Context())
		}
		proxy.ServeHTTP(w, r)
	}))
	t.Cleanup(func() { g.open(); front.CloseClientConnections(); front.Close() })
	v["url"] = front.URL
	return v, g
}

type lockedBuffer struct {
	mu sync.Mutex
	b  bytes.Buffer
}

func (l *lockedBuffer) Write(p []byte) (int, error) {
	l.mu.Lock()
	defer l.mu.Unlock()
	return l.b.Write(p)
}
func (l *lockedBuffer) String() string {
	l.mu.Lock()
	defer l.mu.Unlock()
	return l.b.String()
}

// captureLogs 收集標準日誌與 slog 輸出。
func captureLogs(t *testing.T) *lockedBuffer {
	t.Helper()
	buf := new(lockedBuffer)
	previous, output := slog.Default(), log.Writer()
	slog.SetDefault(slog.New(slog.NewTextHandler(buf, &slog.HandlerOptions{Level: slog.LevelDebug})))
	log.SetOutput(buf)
	t.Cleanup(func() { slog.SetDefault(previous); log.SetOutput(output) })
	return buf
}

// noSecrets 核對紀錄、設定、日誌與所有回應都不含憑證值。
func (h *harness) noSecrets(logs *lockedBuffer) {
	h.t.Helper()
	found := map[string]string{"日誌": logs.String(), "HTTP 回應": h.responses.String()}
	err := filepath.WalkDir(h.dir, func(path string, d fs.DirEntry, err error) error {
		if err != nil || d.IsDir() {
			return err
		}
		data, err := os.ReadFile(path)
		found[path] = string(data)
		return err
	})
	if err != nil {
		h.t.Fatal(err)
	}
	for where, text := range found {
		for _, secret := range []string{modelKey, proxyKey, agentKey, "Bearer "} {
			// MCP 工具回應與合成目錄不應含任何憑證值。
			if strings.Contains(text, secret) {
				h.t.Errorf("%s 含憑證字樣 %q", where, secret)
			}
		}
	}
}
