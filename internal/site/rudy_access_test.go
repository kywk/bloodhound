package site_test

import (
	"encoding/json"
	"strings"
	"testing"

	"github.com/kywk/rudy/rudytest"
)

func (h *harness) readCatalog() obj {
	h.t.Helper()
	var data obj
	raw, err := readAll(h.catalog)
	if err != nil || json.Unmarshal(raw, &data) != nil {
		h.t.Fatal("讀取目錄", err)
	}
	return data
}

// revocations 是兩類撤權：停用管道與移除證據。
func revocations() map[string]func(*harness) {
	return map[string]func(*harness){
		"provider disabled": func(h *harness) {
			if w := h.call("owner", "PUT", "/api/settings", `{"providers":[],"defaultMode":"off"}`); w.Code != 200 {
				h.t.Fatal(w.Code, w.Body.String())
			}
		},
		"evidence removed": func(h *harness) {
			data := h.readCatalog()
			data["edges"].([]any)[0].(obj)["excerpt"] = ""
			h.writeJSON(h.catalog, data)
		},
		"destination removed": func(h *harness) { h.configure(nil) },
		"reader removed": func(h *harness) {
			raw, err := readAll(h.cfg)
			if err != nil {
				h.t.Fatal(err)
			}
			h.write(h.cfg, []byte(strings.Replace(string(raw), `"analyst":"reader"`, `"other":"reader"`, 1)))
		},
	}
}

// A23：送件前撤權，不送件。以 4 個停住的模型工作占滿背景工作，讓目標案件停在 queued。
func TestRudyRevokeBeforeSend(t *testing.T) {
	for name, revoke := range revocations() {
		for _, mode := range channels {
			t.Run(name+"/"+mode, func(t *testing.T) {
				m := newMocks(t)
				llm, g := gatedModel(t, m, false)
				providers := []obj{llm, m.provider("a2a"), m.provider("corgi")}
				h := newSite(t, providers)
				var blockers []string
				for range 4 {
					blockers = append(blockers, h.submit("llm").ID)
				}
				for range 4 {
					<-g.arrived
				}
				target := h.submit(mode).ID
				if status := h.recordStatus(target); status != "queued" {
					t.Fatalf("目標案件應停在 queued，實際 %s", status)
				}
				revoke(h)
				g.open()
				for _, id := range blockers {
					h.finishRecord(id)
				}
				if status := h.finishRecord(target); status != "restricted" {
					t.Error("狀態", status)
				}
				h.notAdopted(target)
				other := m.work(mode)
				if mode == "llm" {
					other -= 4
				}
				if other > 0 {
					t.Error("撤權後送件", other)
				}
			})
		}
	}
}

// A23：執行中與採用前撤權，不採用成果、不重送、不取消。
func TestRudyRevokeInFlight(t *testing.T) {
	for name, revoke := range revocations() {
		for _, mode := range []string{"a2a", "corgi"} {
			t.Run(name+"/running/"+mode, func(t *testing.T) {
				m := newMocks(t)
				h := newSite(t, []obj{m.provider(mode)})
				m.reply(mode, answer, 3)
				id := h.submit(mode).ID
				eventually(t, "查件", func() bool { return m.server(mode).Count(rudytest.Get) > 0 })
				revoke(h)
				if status := h.finishRecord(id); status != "restricted" {
					t.Error("狀態", status)
				}
				h.notAdopted(id)
				if m.work(mode) != 1 || m.server(mode).Count(rudytest.Cancel) != 0 {
					t.Error(m.work(mode), m.server(mode).Count(rudytest.Cancel))
				}
			})
		}
		for phase, after := range map[string]bool{"running": false, "before adoption": true} {
			t.Run(name+"/"+phase+"/llm", func(t *testing.T) {
				m := newMocks(t)
				llm, g := gatedModel(t, m, after)
				h := newSite(t, []obj{llm})
				m.reply("llm", answer, 0)
				id := h.submit("llm").ID
				<-g.arrived
				revoke(h)
				g.open()
				if status := h.finishRecord(id); status != "restricted" {
					t.Error("狀態", status)
				}
				h.notAdopted(id)
				if m.work("llm") != 1 {
					t.Error(m.work("llm"))
				}
			})
		}
	}
}

// A23：MCP 只在執行中、以正確的案件授權讀取該案證據。
func TestRudyScopedMCP(t *testing.T) {
	m := newMocks(t)
	h := newSite(t, []obj{m.provider("a2a")})
	m.reply("a2a", answer, 4)
	m.reply("a2a", answer, 4)
	first, second := h.submit("a2a").ID, h.submit("a2a").ID
	eventually(t, "兩案送件", func() bool { return m.a2a.Count(rudytest.Send) == 2 })
	grants := map[string]string{}
	for _, r := range m.a2a.Requests(rudytest.Send) {
		id, grant := sent(r.Body, "reportId"), sent(r.Body, "mcpGrant")
		if grant == "" {
			t.Fatal("封包缺少 mcpGrant")
		}
		grants[id] = grant
		if got := sent(r.Body, "messageId"); got != id {
			t.Error("訊息識別碼應為案件識別碼", got)
		}
	}
	if len(grants) != 2 || grants[first] == grants[second] {
		t.Fatal("授權未按案發給", grants)
	}
	if got := h.tool(first, grants[first]); !strings.Contains(got, "OrderClient.java") {
		t.Error("執行中讀不到證據", got)
	}
	for name, got := range map[string]string{
		"他案授權":  h.tool(first, grants[second]),
		"錯誤授權":  h.tool(first, strings.Repeat("0", 32)),
		"不存在案件": h.tool(strings.Repeat("0", 32), grants[first]),
	} {
		if strings.Contains(got, "OrderClient.java") || !strings.Contains(got, "isError") {
			t.Error(name, got)
		}
	}
	if w := h.call("wrong-agent-key", "POST", "/mcp/demo", "{}"); w.Code != 401 {
		t.Error("錯誤的 Agent 憑證", w.Code)
	}
	for _, id := range []string{first, second} {
		h.expect(h.finish(id), "ready")
		if got := h.tool(id, grants[id]); strings.Contains(got, "OrderClient.java") || !strings.Contains(got, "isError") {
			t.Error("完工後仍可讀取", got)
		}
	}
}
