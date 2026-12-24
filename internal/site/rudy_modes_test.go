package site_test

import (
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"net/http/httputil"
	"net/url"
	"reflect"
	"slices"
	"strings"
	"sync/atomic"
	"testing"

	"github.com/kywk/rudy/rudytest"
)

// A02、A17、A23：同一合成案件走四種管道，報告與引用等效，各服務只收到一次工作。
func TestRudyEquivalentModes(t *testing.T) {
	m := newMocks(t)
	h := newSite(t, m.providers())
	logs := captureLogs(t)
	for _, mode := range channels {
		m.reply(mode, answer, 0)
	}
	got := map[string]report{}
	for _, mode := range append([]string{"off"}, channels...) {
		before := map[string]int{}
		for _, c := range channels {
			before[c] = m.total(c)
		}
		r := h.submit(mode)
		if mode != "off" {
			r = h.finish(r.ID)
		}
		got[mode] = h.get(r.ID)
		for _, c := range channels {
			if c != mode && m.total(c) != before[c] {
				t.Errorf("管道 %s 連線到未選用的 %s", mode, c)
			}
		}
	}
	h.expect(got["off"], "off")
	base := got["off"]
	for _, mode := range channels {
		r := got[mode]
		h.expect(r, "ready")
		if !reflect.DeepEqual(r.Stats, base.Stats) || string(r.Paths) != string(base.Paths) ||
			string(r.Evid) != string(base.Evid) || string(r.Gaps) != string(base.Gaps) {
			t.Errorf("%s 的分析內容與 off 不同", mode)
		}
		if r.AI.Explanation != "須重算" || !slices.Equal(r.AI.EvidenceIDs, []string{"e1"}) || !slices.Equal(r.AI.Verification, []string{"比對總額"}) {
			t.Errorf("%s 判讀內容不同：%+v", mode, r.AI)
		}
		if m.work(mode) != 1 {
			t.Errorf("%s 工作次數 %d", mode, m.work(mode))
		}
		for _, op := range []rudytest.Operation{rudytest.Cancel, rudytest.CreateSubproject, rudytest.Other} {
			if n := m.server(mode).Count(op); n != 0 {
				t.Errorf("%s 收到 %d 次 %s", mode, n, op)
			}
		}
	}
	for _, mode := range channels {
		var ops []string
		for _, r := range m.server(mode).Requests() {
			ops = append(ops, string(r.Operation))
		}
		t.Logf("%s 請求：%v", mode, ops)
	}
	// 約定 5：直連 Agent 送件不讀名片，固定 HTTP+JSON，一次送件即完成。
	if m.a2a.Count(rudytest.Card) != 0 || m.total("a2a") != 1 {
		t.Error("直連 Agent 請求與舊行為不同", m.total("a2a"))
	}
	if m.total("llm") != 1 {
		t.Error("模型請求次數", m.total("llm"))
	}
	h.noSecrets(logs)
}

// 串流以外的查件路徑：任務執行一段時間後完成，成果以文字或 JSON 提供皆可。
func TestRudyPollingAndTextOutput(t *testing.T) {
	m := newMocks(t)
	h := newSite(t, m.providers())
	m.a2a.Reply(rudytest.TaskReply{Working: 2, Text: answer})
	m.reply("corgi", answer, 2)
	for _, mode := range []string{"a2a", "corgi"} {
		h.expect(h.finish(h.submit(mode).ID), "ready")
		if m.work(mode) != 1 || m.server(mode).Count(rudytest.Get) == 0 {
			t.Errorf("%s 工作 %d、查件 %d", mode, m.work(mode), m.server(mode).Count(rudytest.Get))
		}
	}
}

// A02：關閉 AI 時零連線，原功能可用；沒有任何來源或金鑰也一樣。
func TestRudyOffMakesNoConnection(t *testing.T) {
	m := newMocks(t)
	h := newSite(t, m.providers())
	t.Setenv(keyEnv, "")
	r := h.submit("off")
	h.expect(h.get(r.ID), "off")
	if r.Stats["affected"] != float64(4) {
		t.Error("分析結果改變", r.Stats)
	}
	for _, mode := range channels {
		if n := m.total(mode); n != 0 {
			t.Errorf("%s 收到 %d 個請求", mode, n)
		}
	}
	none := newSite(t, nil)
	none.expect(none.get(none.submit("off").ID), "off")
}

// A02：單獨啟用直連模型或外部 Agent 不需要 Corgi 服務或金鑰。
func TestRudyDirectWithoutCorgi(t *testing.T) {
	for _, mode := range []string{"llm", "a2a"} {
		t.Run(mode, func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider(mode)})
			m.reply(mode, answer, 0)
			h.expect(h.finish(h.submit(mode).ID), "ready")
			if m.total("corgi") != 0 || m.work(mode) != 1 {
				t.Fatal(m.total("corgi"), m.work(mode))
			}
			w := h.call("analyst", "POST", "/api/reports", `{"mode":"corgi",`+changeBody)
			if w.Code != 400 {
				t.Error("未啟用的管道被接受", w.Code)
			}
		})
	}
}

// 約定 3：三種管道的連線測試都不推論、不建立任務。
func TestRudyConnectionTest(t *testing.T) {
	m := newMocks(t)
	h := newSite(t, m.providers())
	logs := captureLogs(t)
	for _, mode := range channels {
		t.Run(mode, func(t *testing.T) {
			v := m.provider(mode)
			body, _ := json.Marshal(v)
			if w := h.call("owner", "POST", "/api/settings/test", string(body)); w.Code != 200 {
				t.Fatal(w.Code, w.Body.String())
			}
			s := m.server(mode)
			if m.work(mode) != 0 || s.Count(rudytest.Cancel) != 0 || s.Count(rudytest.CreateSubproject) != 0 || m.total(mode) == 0 {
				t.Fatalf("推論或派工：%+v", s.Requests())
			}
			for _, r := range s.Requests() {
				if r.Method != http.MethodGet {
					t.Error("連線測試送出非 GET 請求", r.Method, r.Path)
				}
			}
			if mode == "llm" && s.Count(rudytest.Models) == 0 {
				t.Error("模型連線測試沒有查模型清單")
			}
			// 直連 Agent 只讀名片核對，不查任務清單。
			if mode == "a2a" && (s.Count(rudytest.Card) == 0 || s.Count(rudytest.Card) != m.total(mode)) {
				t.Error("直連 Agent 連線測試請求", s.Requests())
			}
			// 憑證錯誤時明確失敗，不回傳憑證。
			s.Revoke()
			defer s.Restore()
			if w := h.call("owner", "POST", "/api/settings/test", string(body)); w.Code == 200 {
				t.Error("撤銷憑證後連線測試仍成功")
			}
			if m.work(mode) != 0 {
				t.Error("失敗時改用試跑")
			}
			if w := h.call("analyst", "POST", "/api/settings/test", string(body)); w.Code != 403 {
				t.Error("非管理者可測試連線", w.Code)
			}
		})
	}
	h.noSecrets(logs)
}

// PM 裁定：直連 Agent 的連線測試核對名片；送件不讀名片，沒有名片的 Agent 仍可正常使用。
func TestRudyAgentCard(t *testing.T) {
	m := newMocks(t)
	v := m.provider("a2a")
	target, _ := url.Parse(v["url"].(string))
	proxy := httputil.NewSingleHostReverseProxy(&url.URL{Scheme: target.Scheme, Host: target.Host})
	var cards, others atomic.Int32
	front := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if strings.HasSuffix(r.URL.Path, "agent-card.json") {
			cards.Add(1)
			http.NotFound(w, r)
			return
		}
		others.Add(1)
		proxy.ServeHTTP(w, r)
	}))
	defer front.Close()
	v["url"] = front.URL + "/a2a"
	h := newSite(t, []obj{v})
	body, _ := json.Marshal(v)
	if w := h.call("owner", "POST", "/api/settings/test", string(body)); w.Code == 200 {
		t.Error("沒有名片仍通過連線測試")
	}
	if cards.Load() == 0 || others.Load() != 0 {
		t.Error("連線測試請求", cards.Load(), others.Load())
	}
	if w := h.call("owner", "PUT", "/api/settings", `{"defaultMode":"a2a","providers":[`+string(body)+`]}`); w.Code != 200 {
		t.Fatal("沒有名片的 Agent 無法儲存", w.Code, w.Body.String())
	}
	before := cards.Load()
	m.reply("a2a", answer, 1)
	h.expect(h.finish(h.submit("a2a").ID), "ready")
	if cards.Load() != before || m.work("a2a") != 1 {
		t.Error("送件讀取名片或重送", cards.Load()-before, m.work("a2a"))
	}

	// 名片宣告的介面網址與設定不符時，連線測試失敗。
	mismatch := m.provider("a2a")
	mismatch["url"] = strings.TrimSuffix(mismatch["url"].(string), "/a2a")
	other := newSite(t, []obj{mismatch})
	body, _ = json.Marshal(mismatch)
	if w := other.call("owner", "POST", "/api/settings/test", string(body)); w.Code == 200 {
		t.Error("介面不符仍通過連線測試")
	}
	if m.work("a2a") != 1 {
		t.Error("連線測試送件")
	}
}

// 約定 11：模型維持原有的 JSON 物件模式。
func TestRudyModelJSONObject(t *testing.T) {
	m := newMocks(t)
	h := newSite(t, []obj{m.provider("llm")})
	m.reply("llm", answer, 0)
	h.expect(h.finish(h.submit("llm").ID), "ready")
	var body struct {
		Format struct {
			Type string `json:"type"`
		} `json:"response_format"`
	}
	requests := m.llm.Requests(rudytest.Inference)
	if len(requests) != 1 || json.Unmarshal(requests[0].Body, &body) != nil || body.Format.Type != "json_object" {
		t.Fatalf("response_format 不是 json_object：%+v", body)
	}
	// JSON 物件模式不帶 Schema，輸出格式須寫在指示中。
	for _, field := range []string{"explanation", "evidenceIds", "verification"} {
		if !strings.Contains(string(requests[0].Body), field) {
			t.Error("指示缺少輸出欄位", field)
		}
	}
}

// 接受的行為差異：Agent 成果可另附文字，只採用唯一的 JSON。
func TestRudyAgentTextBesideJSON(t *testing.T) {
	m := newMocks(t)
	h := newSite(t, []obj{m.provider("a2a")})
	m.a2a.Reply(rudytest.TaskReply{Text: "附註", Data: json.RawMessage(answer)})
	r := h.finish(h.submit("a2a").ID)
	h.expect(r, "ready")
	if r.AI.Explanation != "須重算" {
		t.Error(r.AI)
	}
}

// 約定 3：端點沒有模型清單時明確回報，不改用試跑。
func TestRudyConnectionTestWithoutModelList(t *testing.T) {
	m := newMocks(t)
	v := m.provider("llm")
	target, _ := url.Parse(v["url"].(string))
	proxy := httputil.NewSingleHostReverseProxy(target)
	posts := 0
	front := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method == http.MethodPost {
			posts++
		}
		if strings.HasSuffix(r.URL.Path, "/models") {
			http.NotFound(w, r)
			return
		}
		proxy.ServeHTTP(w, r)
	}))
	defer front.Close()
	v["url"] = front.URL
	h := newSite(t, []obj{v})
	body, _ := json.Marshal(v)
	w := h.call("owner", "POST", "/api/settings/test", string(body))
	if w.Code == 200 || posts != 0 || m.work("llm") != 0 {
		t.Fatal(w.Code, posts, m.work("llm"), w.Body.String())
	}
	t.Log("缺少模型清單的回覆：", strings.TrimSpace(w.Body.String()))
}

// 約定 2：設定格式與部署前綴沿用，模型網址不重複加版本。
func TestRudyModelPathPrefix(t *testing.T) {
	m := newMocks(t)
	v := m.provider("llm")
	target, _ := url.Parse(v["url"].(string))
	proxy := httputil.NewSingleHostReverseProxy(target)
	var paths []string
	front := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		paths = append(paths, r.URL.Path)
		r.URL.Path = strings.TrimPrefix(r.URL.Path, "/gw/team")
		proxy.ServeHTTP(w, r)
	}))
	defer front.Close()
	v["url"] = front.URL + "/gw/team"
	h := newSite(t, []obj{v})
	m.reply("llm", answer, 0)
	h.expect(h.finish(h.submit("llm").ID), "ready")
	if !slices.Equal(paths, []string{"/gw/team/v1/chat/completions"}) {
		t.Fatal(paths)
	}
}

// 約定 9、A23：引用與格式核對不放寬，遠端終態對應不變。
func TestRudyStatusMapping(t *testing.T) {
	bad := map[string]struct {
		out    string
		status []string
	}{
		"unknown evidence": {`{"explanation":"x","evidenceIds":["nope"],"verification":["v"]}`, []string{"invalid"}},
		"no evidence":      {`{"explanation":"x","evidenceIds":[],"verification":["v"]}`, []string{"invalid"}},
		"extra field":      {`{"explanation":"x","evidenceIds":["e1"],"verification":["v"],"more":1}`, []string{"failed"}},
		"not an object":    {`[1]`, []string{"failed"}},
	}
	for name, tc := range bad {
		for _, mode := range channels {
			t.Run(name+"/"+mode, func(t *testing.T) {
				m := newMocks(t)
				h := newSite(t, []obj{m.provider(mode)})
				m.reply(mode, tc.out, 0)
				r := h.finish(h.submit(mode).ID)
				h.expect(r, tc.status...)
				if m.work(mode) != 1 {
					t.Error("重送", m.work(mode))
				}
			})
		}
	}
	states := map[string]string{
		"TASK_STATE_REJECTED": "rejected", "TASK_STATE_CANCELED": "canceled", "TASK_STATE_FAILED": "failed",
		"TASK_STATE_INPUT_REQUIRED": "failed", "TASK_STATE_AUTH_REQUIRED": "failed",
	}
	for state, want := range states {
		for _, mode := range []string{"a2a", "corgi"} {
			for _, working := range []int{0, 1} {
				t.Run(fmt.Sprintf("%s/%s/working=%d", state, mode, working), func(t *testing.T) {
					m := newMocks(t)
					v := m.provider(mode)
					v["timeout"] = 5
					h := newSite(t, []obj{v})
					task := rudytest.TaskReply{State: state, Working: working}
					if mode == "a2a" {
						m.a2a.Reply(task)
					} else {
						m.corgi.Reply(rudytest.CorgiReply{TaskReply: task})
					}
					h.expect(h.finish(h.submit(mode).ID), want)
					if m.work(mode) != 1 || m.server(mode).Count(rudytest.Cancel) != 0 {
						t.Error(m.work(mode), m.server(mode).Count(rudytest.Cancel))
					}
				})
			}
		}
	}
	t.Run("model refusal", func(t *testing.T) {
		m := newMocks(t)
		h := newSite(t, []obj{m.provider("llm")})
		m.llm.Reply(rudytest.ModelReply{Refusal: "不回答"})
		h.expect(h.finish(h.submit("llm").ID), "failed")
	})
}
