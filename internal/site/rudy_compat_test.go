package site_test

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"net/http/httputil"
	"net/url"
	"testing"

	"github.com/kywk/rudy/rudytest"
)

// 切換前送件帶 returnImmediately，任務編號才能在完成前保存（約定 6）。封包以單一 data 片段送出。
func TestRudySubmissionShape(t *testing.T) {
	for _, mode := range []string{"a2a", "corgi"} {
		t.Run(mode, func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider(mode)})
			m.reply(mode, answer, 0)
			r := h.finish(h.submit(mode).ID)
			h.expect(r, "ready")
			var body struct {
				Message struct {
					MessageID string
					Role      string
					Parts     []struct {
						Data struct{ ReportID string }
					}
				}
				Configuration struct{ ReturnImmediately bool }
			}
			raw := m.server(mode).Requests(rudytest.Send)[0].Body
			if json.Unmarshal(raw, &body) != nil || body.Message.MessageID != r.ID || body.Message.Role != "ROLE_USER" ||
				len(body.Message.Parts) != 1 || body.Message.Parts[0].Data.ReportID != r.ID {
				t.Fatalf("%s", raw)
			}
			if !body.Configuration.ReturnImmediately {
				t.Error("送件沒有要求立即返回")
			}
		})
	}
}

// 直連 Agent 立即回覆訊息時直接採用，不查件。
func TestRudyAgentImmediateMessage(t *testing.T) {
	m := newMocks(t)
	h := newSite(t, []obj{m.provider("a2a")})
	m.a2a.Reply(rudytest.TaskReply{Message: answer})
	h.expect(h.finish(h.submit("a2a").ID), "ready")
	if m.total("a2a") != 1 {
		t.Error(m.a2a.Requests())
	}
}

// 模型與 Agent 可不設金鑰，且不送 Authorization。
func TestRudyWithoutKey(t *testing.T) {
	for _, mode := range []string{"llm", "a2a"} {
		t.Run(mode, func(t *testing.T) {
			m := newMocks(t)
			v := m.provider(mode)
			target, _ := url.Parse(v["url"].(string))
			proxy := httputil.NewSingleHostReverseProxy(&url.URL{Scheme: target.Scheme, Host: target.Host})
			front := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.Header.Get("Authorization") != "" {
					t.Error("未設定金鑰卻送出 Authorization")
				}
				r.Header.Set("Authorization", "Bearer "+modelKey)
				proxy.ServeHTTP(w, r)
			}))
			defer front.Close()
			// 直連 Agent 的查件不需名片，代理後仍可使用。
			v["url"], v["keyEnv"] = front.URL+target.Path, ""
			h := newSite(t, []obj{v})
			m.reply(mode, answer, 0)
			h.expect(h.finish(h.submit(mode).ID), "ready")
		})
	}
}

// 約定 2：舊版接受的設定值，升級後仍可讀取。只讀設定，不連線。
func TestRudyExistingSettingsRemainReadable(t *testing.T) {
	m := newMocks(t)
	for name, change := range map[string]obj{
		"fully qualified host":   {"url": "https://model.example.invalid."},
		"model with outer space": {"model": "synthetic-model "},
		"trailing slash":         {"url": "https://model.example.invalid/prefix/"},
	} {
		t.Run(name, func(t *testing.T) {
			v := m.provider("llm")
			v["url"], v["model"] = "https://model.example.invalid", "synthetic-model"
			for k, value := range change {
				v[k] = value
			}
			h := newSite(t, []obj{v})
			if w := h.call("owner", "GET", "/api/settings", ""); w.Code != 200 {
				t.Error("舊設定無法讀取", w.Code, w.Body.String())
			}
		})
	}
}
