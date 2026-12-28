package site_test

import (
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"github.com/kywk/rudy/rudytest"
)

// A10、A23：送件回應遺失、未受理與各種 HTTP 錯誤。任何情況都不重送。
func TestRudySubmitFaultsNeverResubmit(t *testing.T) {
	faults := map[string]struct {
		fault rudytest.Fault
		want  string
	}{
		"lose response": {rudytest.LoseResponse(), "uncertain"},
		"disconnect":    {rudytest.Disconnect(), "uncertain"},
		"malformed":     {rudytest.Malformed(), "uncertain"},
		"503":           {rudytest.Unavailable(), "uncertain"},
		"403":           {rudytest.Forbidden(), "failed"},
		"401":           {rudytest.Unauthorized(), "failed"},
		"429":           {rudytest.RateLimited(time.Second), "failed"},
		"stall":         {rudytest.Stall(), "uncertain"},
	}
	for name, tc := range faults {
		for _, mode := range channels {
			t.Run(name+"/"+mode, func(t *testing.T) {
				m := newMocks(t)
				v := m.provider(mode)
				if name == "stall" {
					v["timeout"] = 1
				}
				h := newSite(t, []obj{v})
				logs := captureLogs(t)
				m.reply(mode, answer, 0)
				m.server(mode).Fail(submitOp(mode), tc.fault)
				r := h.finish(h.submit(mode).ID)
				want := tc.want
				// Corgi 依訊息識別碼查回：Gateway 已受理時採用原任務。
				if mode == "corgi" && name == "lose response" {
					want = "ready"
				}
				h.expect(r, want)
				time.Sleep(300 * time.Millisecond)
				if m.work(mode) != 1 {
					t.Error("工作次數", m.work(mode))
				}
				if n := m.server(mode).Count(rudytest.Cancel); n != 0 {
					t.Error("自行取消", n)
				}
				if mode != "corgi" && m.server(mode).Count(rudytest.Lookup) != 0 {
					t.Error("非 Corgi 管道查回")
				}
				if mode == "corgi" && name == "lose response" && m.server(mode).Count(rudytest.Lookup) != 1 {
					t.Error("查回次數", m.server(mode).Count(rudytest.Lookup))
				}
				h.noSecrets(logs)
			})
		}
	}
}

// A10：Corgi 查回本身失敗或查無時維持未確認。
func TestRudyCorgiRecoveryFailure(t *testing.T) {
	for name, prepare := range map[string]func(mocks){
		"lookup unavailable": func(m mocks) {
			m.corgi.Fail(rudytest.Send, rudytest.LoseResponse())
			m.corgi.Fail(rudytest.Lookup, rudytest.Unavailable(), rudytest.Unavailable(), rudytest.Unavailable(), rudytest.Unavailable())
		},
		"not accepted": func(m mocks) { m.corgi.Fail(rudytest.Send, rudytest.Disconnect()) },
	} {
		t.Run(name, func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider("corgi")})
			m.reply("corgi", answer, 0)
			prepare(m)
			h.expect(h.finish(h.submit("corgi").ID), "uncertain")
			if m.work("corgi") != 1 {
				t.Error("重派", m.work("corgi"))
			}
		})
	}
}

// A10：取得任務編號後查件持續失敗、或等待逾時，不重送也不取消。
func TestRudyQueryFailureAndWaitTimeout(t *testing.T) {
	for _, mode := range []string{"a2a", "corgi"} {
		t.Run(mode+"/query", func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider(mode)})
			m.reply(mode, answer, 1)
			for range 20 {
				m.server(mode).Fail(rudytest.Get, rudytest.Unavailable())
			}
			h.expect(h.finish(h.submit(mode).ID), "uncertain")
			if m.work(mode) != 1 || m.server(mode).Count(rudytest.Cancel) != 0 {
				t.Error(m.work(mode), m.server(mode).Count(rudytest.Cancel))
			}
			// 唯讀查詢最多額外重試兩次。
			if n := m.server(mode).Count(rudytest.Get); n < 1 || n > 3 {
				t.Error("查件次數", n)
			}
		})
		t.Run(mode+"/wait", func(t *testing.T) {
			m := newMocks(t)
			v := m.provider(mode)
			v["timeout"] = 1
			h := newSite(t, []obj{v})
			m.reply(mode, answer, 1000)
			start := time.Now()
			h.expect(h.finish(h.submit(mode).ID), "uncertain")
			if elapsed := time.Since(start); elapsed > 5*time.Second {
				t.Error("超過設定期限", elapsed)
			}
			if m.work(mode) != 1 || m.server(mode).Count(rudytest.Cancel) != 0 {
				t.Error(m.work(mode), m.server(mode).Count(rudytest.Cancel))
			}
		})
	}
}

// A16、約定 4：回條遺失或無效不採用成果，任務視為已完成，不重送。
// PM 同意：回條遺失、無效或公鑰暫時取不到，報告為 invalid。
func TestRudyReceipt(t *testing.T) {
	cases := map[string]rudytest.ReceiptState{"valid": rudytest.ReceiptValid, "missing": rudytest.ReceiptMissing, "tampered": rudytest.ReceiptTampered}
	for name, state := range cases {
		for _, working := range []int{0, 1} {
			t.Run(fmt.Sprintf("%s/working=%d", name, working), func(t *testing.T) {
				m := newMocks(t)
				h := newSite(t, []obj{m.provider("corgi")})
				logs := captureLogs(t)
				m.corgi.Reply(rudytest.CorgiReply{TaskReply: rudytest.TaskReply{Working: working, Data: json.RawMessage(answer)}, Receipt: state})
				r := h.finish(h.submit("corgi").ID)
				if state == rudytest.ReceiptValid {
					h.expect(r, "ready")
				} else {
					h.expect(r, "invalid")
					h.notAdopted(r.ID)
				}
				time.Sleep(300 * time.Millisecond)
				if m.work("corgi") != 1 || m.corgi.Count(rudytest.Cancel) != 0 {
					t.Error(m.work("corgi"), m.corgi.Count(rudytest.Cancel))
				}
				h.noSecrets(logs)
			})
		}
	}
}

// 送件後公鑰暫時取不到：無法核對回條，不採用、不重送。
func TestRudyReceiptKeysUnavailable(t *testing.T) {
	m := newMocks(t)
	h := newSite(t, []obj{m.provider("corgi")})
	m.reply("corgi", answer, 2)
	id := h.submit("corgi").ID
	eventually(t, "查件", func() bool { return m.corgi.Count(rudytest.Get) > 0 })
	for range 10 {
		m.corgi.Fail(rudytest.Keys, rudytest.Unavailable())
	}
	h.expect(h.finish(id), "invalid")
	h.notAdopted(id)
	if m.work("corgi") != 1 || m.corgi.Count(rudytest.Cancel) != 0 {
		t.Error(m.work("corgi"), m.corgi.Count(rudytest.Cancel))
	}
}

// 約定 4：名片簽章無效時不送件，連線測試失敗。
func TestRudyCardSignature(t *testing.T) {
	for name, state := range map[string]rudytest.CardState{"unsigned": rudytest.CardUnsigned, "tampered": rudytest.CardTampered} {
		t.Run(name, func(t *testing.T) {
			m := newMocks(t)
			v := m.provider("corgi")
			h := newSite(t, []obj{v})
			m.corgi.SetCard(state)
			h.expect(h.finish(h.submit("corgi").ID), "failed")
			body, _ := json.Marshal(v)
			w := h.call("owner", "POST", "/api/settings/test", string(body))
			t.Log("名片無效時的連線測試：", w.Code)
			if m.work("corgi") != 0 || m.corgi.Count(rudytest.Lookup) != 0 {
				t.Error("名片無效仍送件或查回", m.work("corgi"), m.corgi.Count(rudytest.Lookup))
			}
		})
	}
}

// 暫停的發布別名不接新工作。
func TestRudyPausedAlias(t *testing.T) {
	m := newMocks(t)
	h := newSite(t, []obj{m.provider("corgi")})
	m.corgi.Pause()
	h.expect(h.finish(h.submit("corgi").ID), "failed")
	if m.work("corgi") != 0 {
		t.Error("暫停後仍送件")
	}
}

// 約定 2：金鑰在請求時由環境變數取得，缺少時不連線。
func TestRudyMissingKey(t *testing.T) {
	for _, mode := range channels {
		t.Run(mode, func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider(mode)})
			t.Setenv(keyEnv, "")
			h.expect(h.finish(h.submit(mode).ID), "failed")
			if m.total(mode) != 0 && mode != "corgi" {
				t.Error("缺少金鑰仍連線", m.total(mode))
			}
			if m.work(mode) != 0 {
				t.Error("缺少金鑰仍送件")
			}
		})
	}
}

// PM 裁定 7：送件接受沒有契約的目標，連線測試在契約缺漏時回報失敗。不相容的輸入仍不送件。
func TestRudyCorgiContract(t *testing.T) {
	m := newMocks(t)
	m.corgi.SetInputContract(nil)
	v := m.provider("corgi")
	h := newSite(t, []obj{v})
	body, _ := json.Marshal(v)
	if w := h.call("owner", "POST", "/api/settings/test", string(body)); w.Code == 200 {
		t.Error("缺少契約的目標通過連線測試")
	}
	if m.work("corgi") != 0 {
		t.Error("連線測試送件")
	}
	m.reply("corgi", answer, 0)
	h.expect(h.finish(h.submit("corgi").ID), "ready")

	m.corgi.SetInputContract(json.RawMessage(`{"type":"object","required":["synthetic_missing_field"]}`))
	h.expect(h.finish(h.submit("corgi").ID), "failed")
	if m.work("corgi") != 1 {
		t.Error("不相容的輸入仍送件", m.work("corgi"))
	}
}

// PM 裁定 2：Project 須填正式 ID。以代稱設定時連線測試失敗並提示，且不送件。
func TestRudyCorgiProjectHint(t *testing.T) {
	m := newMocks(t)
	v := m.provider("corgi")
	v["project"] = "demo-slug"
	h := newSite(t, []obj{v})
	body, _ := json.Marshal(v)
	w := h.call("owner", "POST", "/api/settings/test", string(body))
	if w.Code == 200 || !strings.Contains(w.Body.String(), "正式") || !strings.Contains(w.Body.String(), "ID") {
		t.Error("沒有提示核對正式 ID", w.Code, w.Body.String())
	}
	if strings.Contains(w.Body.String(), v["url"].(string)) {
		t.Error("錯誤訊息不應包含端點", w.Body.String())
	}
	h.expect(h.finish(h.submit("corgi").ID), "failed")
	if m.work("corgi") != 0 {
		t.Error("送件")
	}
}

// PM 裁定 4：站點以 private 核准的內網位址仍可使用，未核准或特殊位址不可。只驗設定，不連線。
func TestRudyPrivateApproval(t *testing.T) {
	for address, ok := range map[string]bool{
		"https://10.0.0.1": true, "https://172.16.5.4": true, "https://192.168.1.1": true, "https://[fd00::1]": true,
		"https://169.254.169.254": false, "https://100.64.0.1": false, "https://0.0.0.0": false,
		"https://[fe80::1]": false, "http://10.0.0.1": false,
	} {
		t.Run(address, func(t *testing.T) {
			for _, mode := range channels {
				m := newMocks(t)
				v := m.provider(mode)
				v["url"] = address
				h := prepareSite(t, nil)
				d := destination(v)
				d["private"] = true
				h.writeDestinations(d)
				h.start()
				body, _ := json.Marshal(v)
				w := h.call("owner", "PUT", "/api/settings", `{"providers":[`+string(body)+`]}`)
				if (w.Code == 200) != ok {
					t.Error(mode, address, w.Code, w.Body.String())
				}
			}
		})
	}
}

// 未核准端點：設定、連線測試與保存的設定檔都不得連線。
func TestRudyUnapprovedEndpoint(t *testing.T) {
	approved, other := newMocks(t), newMocks(t)
	h := newSite(t, approved.providers())
	for _, mode := range channels {
		body, _ := json.Marshal(other.provider(mode))
		if w := h.call("owner", "POST", "/api/settings/test", string(body)); w.Code != 400 {
			t.Error(mode, "測試未核准端點", w.Code)
		}
		if w := h.call("owner", "PUT", "/api/settings", `{"providers":[`+string(body)+`]}`); w.Code != 400 {
			t.Error(mode, "保存未核准端點", w.Code)
		}
		for field, value := range map[string]string{"keyEnv": "PROXY_KEY", "alias": "other", "project": "project-9"} {
			v := approved.provider(mode)
			if mode != "corgi" && field != "keyEnv" {
				continue
			}
			v[field] = value
			body, _ := json.Marshal(v)
			if w := h.call("owner", "PUT", "/api/settings", `{"providers":[`+string(body)+`]}`); w.Code != 400 {
				t.Error(mode, field, "核准範圍放寬", w.Code)
			}
		}
	}
	// 直接寫入保存的設定檔。
	h.writeJSON(h.dir+"/demo/settings.json", obj{"defaultMode": "llm", "providers": []obj{other.provider("llm")}})
	if w := h.call("analyst", "POST", "/api/reports", `{"mode":"llm",`+changeBody); w.Code != 400 {
		t.Error("未核准的保存設定被採用", w.Code)
	}
	for _, mode := range channels {
		if other.total(mode) != 0 {
			t.Error("連線到未核准端點", mode)
		}
	}
}

// 約定 1、2：核准範圍不得比原本寬。以下網址即使列入允許清單也要拒絕。
func TestRudyAddressPolicyNotWidened(t *testing.T) {
	for name, address := range map[string]string{
		"public http":     "http://example.invalid",
		"private http":    "http://10.0.0.1",
		"private https":   "https://10.0.0.1",
		"link local":      "https://169.254.169.254",
		"cgnat":           "https://100.64.0.1",
		"unspecified":     "https://0.0.0.0",
		"userinfo":        "https://user:pw@example.invalid",
		"query":           "https://example.invalid/x?k=1",
		"fragment":        "https://example.invalid/x#f",
		"escaped path":    "https://example.invalid/%2e%2e",
		"trailing colon":  "https://example.invalid:",
		"non-http scheme": "file:///etc/passwd",
	} {
		t.Run(name, func(t *testing.T) {
			for _, mode := range channels {
				m := newMocks(t)
				v := m.provider(mode)
				v["url"] = address
				h := newSite(t, nil, v)
				body, _ := json.Marshal(v)
				if w := h.call("owner", "PUT", "/api/settings", `{"providers":[`+string(body)+`]}`); w.Code != 400 {
					t.Error(mode, address, w.Code)
				}
			}
		})
	}
}

// 重新導向不跟隨，憑證不得送到其他目的地。接受的行為差異：送件遇重新導向為 uncertain。
// Corgi 在送件前的查詢即遇到重新導向，確定沒有送件，為 failed。
func TestRudyRedirect(t *testing.T) {
	for mode, want := range map[string]string{"llm": "uncertain", "a2a": "uncertain", "corgi": "failed"} {
		t.Run(mode, func(t *testing.T) {
			m := newMocks(t)
			v := m.provider(mode)
			original, err := url.Parse(v["url"].(string))
			if err != nil {
				t.Fatal(err)
			}
			var posts atomic.Int32
			front := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.Method == http.MethodPost {
					posts.Add(1)
				}
				http.Redirect(w, r, original.Scheme+"://"+original.Host+r.URL.RequestURI(), http.StatusTemporaryRedirect)
			}))
			defer front.Close()
			v["url"] = front.URL + original.Path
			h := newSite(t, []obj{v})
			h.expect(h.finish(h.submit(mode).ID), want)
			if m.total(mode) != 0 {
				t.Errorf("跟隨了重新導向：%+v", m.server(mode).Requests())
			}
			if posts.Load() > 1 {
				t.Error("重送", posts.Load())
			}
		})
	}
}

// 接受的行為差異：缺少 finish_reason 的回覆為 uncertain，不採用、不重送。
func TestRudyMissingFinishReason(t *testing.T) {
	var posts atomic.Int32
	front := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		posts.Add(1)
		content, _ := json.Marshal(answer)
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprintf(w, `{"id":"x","object":"chat.completion","created":0,"model":"rudytest-model","choices":[{"index":0,"message":{"role":"assistant","content":%s}}]}`, content)
	}))
	defer front.Close()
	v := obj{"mode": "llm", "url": front.URL, "model": "rudytest-model", "keyEnv": keyEnv, "project": "", "alias": "", "timeout": 0}
	h := newSite(t, []obj{v})
	r := h.finish(h.submit("llm").ID)
	h.expect(r, "uncertain")
	h.notAdopted(r.ID)
	if posts.Load() != 1 {
		t.Error(posts.Load())
	}
}

// 約定 8：封包超過 2 MiB 時不送件。
func TestRudyPacketLimit(t *testing.T) {
	for _, mode := range channels {
		t.Run(mode, func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider(mode)})
			// Only enlarge evidence used by this case. Expanding every edge
			// makes every authorization check decode a 30 MiB catalog.
			data := h.readCatalog()
			for _, item := range data["edges"].([]any) {
				edge := item.(obj)
				if edge["from"] == "sap:SD:Z_DEMO_ORDER" && edge["field"] == "ORDER.AMOUNT" {
					edge["excerpt"] = strings.Repeat("x", 2<<20)
					break
				}
			}
			h.writeJSON(h.catalog, data)
			submitted := h.submit(mode)
			if len(submitted.Evid) <= 2<<20 {
				t.Fatal("合成證據未超過封包上限")
			}
			r := h.finish(submitted.ID)
			h.expect(r, "failed")
			if m.work(mode) != 0 {
				t.Error("超過上限仍送件")
			}
		})
	}
}

// 約定 8：單次回應上限 2 MiB。需要 Rudy 5549240 的 Network.MaxResponseBytes。
func TestRudyResponseLimit(t *testing.T) {
	out := func(size int) string {
		return `{"explanation":"` + strings.Repeat("a", size) + `","evidenceIds":["e1"],"verification":["v"]}`
	}
	for _, mode := range channels {
		t.Run(mode+"/under", func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider(mode)})
			// 事件與查件回應另含外層欄位，保留足夠餘裕。
			m.reply(mode, out(3<<19), 0)
			h.expect(h.finish(h.submit(mode).ID), "ready")
		})
		t.Run(mode+"/over", func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider(mode)})
			m.reply(mode, out(3<<20), 0)
			r := h.finish(h.submit(mode).ID)
			h.expect(r, "uncertain")
			if m.work(mode) != 1 {
				t.Error(m.work(mode))
			}
		})
		if mode != "llm" {
			t.Run(mode+"/over on query", func(t *testing.T) {
				m := newMocks(t)
				h := newSite(t, []obj{m.provider(mode)})
				m.reply(mode, out(3<<20), 1)
				h.expect(h.finish(h.submit(mode).ID), "uncertain")
				if m.work(mode) != 1 {
					t.Error(m.work(mode))
				}
			})
		}
	}
}
