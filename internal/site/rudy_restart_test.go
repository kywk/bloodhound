package site_test

import (
	"os"
	"strings"
	"testing"

	"github.com/kywk/rudy/rudytest"
)

func readAll(path string) ([]byte, error) { return os.ReadFile(path) }

// interrupt 送件並在開始查件後停止服務，回傳案件識別碼。
func interrupt(t *testing.T, h *harness, m mocks, mode string, receipt rudytest.ReceiptState, working int) string {
	t.Helper()
	task := rudytest.TaskReply{Working: working, Data: []byte(answer)}
	if mode == "a2a" {
		m.a2a.Reply(task)
	} else {
		m.corgi.Reply(rudytest.CorgiReply{TaskReply: task, Receipt: receipt})
	}
	id := h.submit(mode).ID
	eventually(t, "查件", func() bool { return m.server(mode).Count(rudytest.Get) > 0 })
	h.halt()
	if status := h.recordStatus(id); status != "running" {
		t.Fatalf("停機後應維持 running，實際 %s", status)
	}
	return id
}

// A10、A23：收到任務編號即保存，重啟後查原任務，不重送。
func TestRudyRestartResumesNewRecord(t *testing.T) {
	for _, mode := range []string{"a2a", "corgi"} {
		t.Run(mode, func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider(mode)})
			logs := captureLogs(t)
			id := interrupt(t, h, m, mode, rudytest.ReceiptValid, 3)
			if h.record(id)["Task"] == "" {
				t.Error("任務編號未保存")
			}
			gets := m.server(mode).Count(rudytest.Get)
			h.start()
			h.expect(h.finish(id), "ready")
			if m.work(mode) != 1 || m.server(mode).Count(rudytest.Get) <= gets || m.server(mode).Count(rudytest.Cancel) != 0 {
				t.Error(m.work(mode), m.server(mode).Count(rudytest.Get), gets)
			}
			h.noSecrets(logs)
		})
	}
	// 接續後仍依回條政策核對。
	for name, state := range map[string]rudytest.ReceiptState{"missing": rudytest.ReceiptMissing, "tampered": rudytest.ReceiptTampered} {
		t.Run("corgi receipt "+name, func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider("corgi")})
			id := interrupt(t, h, m, "corgi", state, 2)
			h.start()
			h.expect(h.finish(id), "invalid")
			h.notAdopted(id)
			if m.work("corgi") != 1 {
				t.Error(m.work("corgi"))
			}
		})
	}
}

// A23：重啟接續期間，原案授權仍可讀取證據。
func TestRudyRestartKeepsScopedMCP(t *testing.T) {
	m := newMocks(t)
	h := newSite(t, []obj{m.provider("a2a")})
	id := interrupt(t, h, m, "a2a", rudytest.ReceiptValid, 5)
	grant := sent(m.a2a.Requests(rudytest.Send)[0].Body, "mcpGrant")
	gets := m.a2a.Count(rudytest.Get)
	h.start()
	eventually(t, "接續查件", func() bool { return m.a2a.Count(rudytest.Get) > gets })
	if got := h.tool(id, grant); !strings.Contains(got, "OrderClient.java") {
		t.Error("接續期間讀不到證據", got)
	}
	h.expect(h.finish(id), "ready")
}

// A10：切換前格式、只有任務編號的紀錄，設定未變更時以原目標查件。
func TestRudyLegacyRecordWithTask(t *testing.T) {
	for _, mode := range []string{"a2a", "corgi"} {
		for _, status := range []string{"running", "queued"} {
			t.Run(mode+"/"+status, func(t *testing.T) {
				m := newMocks(t)
				h := newSite(t, []obj{m.provider(mode)})
				m.reply(mode, answer, 1)
				task := m.gatewayTask(t, mode, "legacy-message")
				id := h.legacy(m.provider(mode), status, task)
				h.start()
				h.expect(h.finish(id), "ready")
				if m.work(mode) != 1 || m.server(mode).Count(rudytest.Get) == 0 || m.server(mode).Count(rudytest.Lookup) != 0 {
					t.Errorf("%+v", m.server(mode).Requests())
				}
			})
		}
	}
	for name, state := range map[string]rudytest.ReceiptState{"missing": rudytest.ReceiptMissing, "tampered": rudytest.ReceiptTampered} {
		t.Run("corgi receipt "+name, func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider("corgi")})
			m.corgi.Reply(rudytest.CorgiReply{TaskReply: rudytest.TaskReply{Data: []byte(answer)}, Receipt: state})
			task := m.gatewayTask(t, "corgi", "legacy-message")
			id := h.legacy(m.provider("corgi"), "running", task)
			h.start()
			h.expect(h.finish(id), "invalid")
			h.notAdopted(id)
		})
	}
	// 原目標查無任務：未確認，不重送。
	for _, mode := range []string{"a2a", "corgi"} {
		t.Run(mode+"/unknown task", func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider(mode)})
			id := h.legacy(m.provider(mode), "running", "task-999")
			h.start()
			h.expect(h.finish(id), "uncertain")
			if m.work(mode) != 0 {
				t.Error("重送")
			}
		})
	}
}

// 約定 2：切換前已結束的紀錄可直接讀取，不連線。
func TestRudyLegacyFinishedRecord(t *testing.T) {
	m := newMocks(t)
	h := newSite(t, m.providers())
	id := h.legacy(m.provider("llm"), "off", "")
	rec := h.record(id)
	rec["Report"].(obj)["ai"] = obj{"status": "ready", "explanation": "舊結果", "evidenceIds": []string{"e1"}, "verification": []string{"v"}}
	h.writeJSON(h.recordPath(id), rec)
	h.start()
	if r := h.get(id); r.AI.Status != "ready" || r.AI.Explanation != "舊結果" {
		t.Fatalf("%+v", r.AI)
	}
	for _, mode := range channels {
		if m.total(mode) != 0 {
			t.Error("讀取舊紀錄時連線", mode)
		}
	}
}

// 約定 6、7：切換前格式、沒有任務編號的 running 與 queued。
func TestRudyLegacyRecordWithoutTask(t *testing.T) {
	for _, mode := range []string{"llm", "a2a"} {
		t.Run(mode+"/running", func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider(mode)})
			id := h.legacy(m.provider(mode), "running", "")
			h.start()
			h.expect(h.finish(id), "uncertain")
			if m.total(mode) != 0 {
				t.Errorf("%+v", m.server(mode).Requests())
			}
		})
	}
	for _, mode := range channels {
		t.Run(mode+"/queued", func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider(mode)})
			m.reply(mode, answer, 0)
			id := h.legacy(m.provider(mode), "queued", "")
			h.start()
			h.expect(h.finish(id), "ready")
			if m.work(mode) != 1 {
				t.Error(m.work(mode))
			}
		})
	}
	t.Run("corgi/running found", func(t *testing.T) {
		m := newMocks(t)
		h := newSite(t, []obj{m.provider("corgi")})
		id := h.legacy(m.provider("corgi"), "running", "")
		m.reply("corgi", answer, 1)
		m.gatewayTask(t, "corgi", id) // 舊版以案件識別碼作為訊息識別碼。
		h.start()
		h.expect(h.finish(id), "ready")
		if m.work("corgi") != 1 || m.corgi.Count(rudytest.Lookup) != 1 {
			t.Errorf("%+v", m.corgi.Requests())
		}
	})
	t.Run("corgi/running not found", func(t *testing.T) {
		m := newMocks(t)
		h := newSite(t, []obj{m.provider("corgi")})
		id := h.legacy(m.provider("corgi"), "running", "")
		h.start()
		h.expect(h.finish(id), "uncertain")
		if m.work("corgi") != 0 || m.corgi.Count(rudytest.Lookup) == 0 {
			t.Errorf("%+v", m.corgi.Requests())
		}
	})
}

// crash 讓送件停住，保存當下的紀錄後停止服務，再寫回該紀錄，模擬送件中途當機。
func crash(t *testing.T, h *harness, m mocks, mode string) (id, messageID string) {
	t.Helper()
	m.server(mode).Fail(submitOp(mode), rudytest.Stall())
	id = h.submit(mode).ID
	eventually(t, "送件", func() bool { return m.work(mode) == 1 })
	snapshot, err := readAll(h.recordPath(id))
	if err != nil {
		t.Fatal(err)
	}
	h.halt()
	h.write(h.recordPath(id), snapshot)
	if h.recordStatus(id) != "running" || h.record(id)["Task"] != "" {
		t.Fatalf("送件中紀錄：%s", snapshot)
	}
	if mode != "llm" {
		messageID = sent(m.server(mode).Requests(rudytest.Send)[0].Body, "messageId")
		if messageID == "" {
			t.Fatal("送件缺少訊息識別碼")
		}
	}
	return id, messageID
}

// 約定 7：切換後的紀錄在送件中途當機。Corgi 依原訊息識別碼查回，其他維持未確認。
func TestRudyCrashDuringSend(t *testing.T) {
	for _, mode := range []string{"llm", "a2a", "corgi"} {
		t.Run(mode+"/not found", func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider(mode)})
			id, _ := crash(t, h, m, mode)
			h.start()
			h.expect(h.finish(id), "uncertain")
			if m.work(mode) != 1 {
				t.Error("重送", m.work(mode))
			}
		})
	}
	t.Run("corgi/found", func(t *testing.T) {
		m := newMocks(t)
		h := newSite(t, []obj{m.provider("corgi")})
		id, messageID := crash(t, h, m, "corgi")
		m.reply("corgi", answer, 1)
		m.gatewayTask(t, "corgi", messageID)
		h.start()
		h.expect(h.finish(id), "ready")
		// 停住的送件與此處代建的任務各一次。
		if m.work("corgi") != 2 || len(m.corgi.TaskIDs()) != 1 {
			t.Errorf("%+v", m.corgi.Requests())
		}
	})
}

// PM 同意：Corgi 送件途中關閉服務且沒有任務編號時保留 running，下次啟動依訊息識別碼查回。
func TestRudyShutdownDuringCorgiSend(t *testing.T) {
	for name, accepted := range map[string]bool{"found": true, "not found": false} {
		t.Run(name, func(t *testing.T) {
			m := newMocks(t)
			h := newSite(t, []obj{m.provider("corgi")})
			m.corgi.Fail(rudytest.Send, rudytest.Stall())
			id := h.submit("corgi").ID
			eventually(t, "送件", func() bool { return m.work("corgi") == 1 })
			messageID := sent(m.corgi.Requests(rudytest.Send)[0].Body, "messageId")
			h.halt()
			if status := h.recordStatus(id); status != "running" {
				t.Fatal("停機後狀態", status)
			}
			want, sends := "uncertain", 1
			if accepted {
				m.reply("corgi", answer, 1)
				m.gatewayTask(t, "corgi", messageID)
				want, sends = "ready", 2 // 第二次是此處代建的任務。
			}
			h.start()
			h.expect(h.finish(id), want)
			if m.work("corgi") != sends || m.corgi.Count(rudytest.Lookup) == 0 {
				t.Errorf("%+v", m.corgi.Requests())
			}
		})
	}
}

// A10：改綁到其他端點後，不向新目標查件、查回或送件。
func TestRudyRebindDoesNotQueryNewTarget(t *testing.T) {
	rebind := func(h *harness, v obj) {
		h.configure([]obj{v})
	}
	for _, mode := range []string{"a2a", "corgi"} {
		for _, kind := range []string{"legacy", "new"} {
			t.Run(mode+"/"+kind+" with task", func(t *testing.T) {
				old, other := newMocks(t), newMocks(t)
				h := newSite(t, []obj{old.provider(mode)})
				var id string
				if kind == "legacy" {
					old.reply(mode, answer, 0)
					task := old.gatewayTask(t, mode, "legacy-message")
					id = h.legacy(old.provider(mode), "running", task)
				} else {
					id = interrupt(t, h, old, mode, rudytest.ReceiptValid, 1000)
				}
				h.halt()
				rebind(h, other.provider(mode))
				// 新目標上存在同名任務，查到即代表誤查。
				other.reply(mode, answer, 0)
				other.gatewayTask(t, mode, "decoy")
				before := other.total(mode)
				h.start()
				if status := h.finishRecord(id); status != "restricted" && status != "uncertain" {
					t.Error("狀態", status)
				}
				h.notAdopted(id)
				if other.total(mode) != before {
					t.Errorf("向新目標查件：%+v", other.server(mode).Requests())
				}
			})
		}
	}
	t.Run("corgi/without task", func(t *testing.T) {
		old, other := newMocks(t), newMocks(t)
		h := newSite(t, []obj{old.provider("corgi")})
		id := h.legacy(old.provider("corgi"), "running", "")
		h.halt()
		rebind(h, other.provider("corgi"))
		other.reply("corgi", answer, 0)
		other.gatewayTask(t, "corgi", id)
		before := other.total("corgi")
		h.start()
		if status := h.finishRecord(id); status != "restricted" && status != "uncertain" {
			t.Error("狀態", status)
		}
		h.notAdopted(id)
		if other.total("corgi") != before || old.total("corgi") != 0 {
			t.Error("改綁後仍查回")
		}
	})
}

// A10：改綁發生在送件回應遺失與查回之間時，查回仍固定原目標。
func TestRudyLostReplyAfterRebind(t *testing.T) {
	old, other := newMocks(t), newMocks(t)
	h := newSite(t, []obj{old.provider("corgi")})
	old.reply("corgi", answer, 3)
	old.corgi.Fail(rudytest.Send, rudytest.LoseResponse())
	id := h.submit("corgi").ID
	eventually(t, "送件", func() bool { return old.work("corgi") == 1 })
	h.configure([]obj{other.provider("corgi")})
	if status := h.finishRecord(id); status != "restricted" && status != "uncertain" {
		t.Error("狀態", status)
	}
	h.notAdopted(id)
	if other.total("corgi") != 0 {
		t.Error("向新目標查回", other.corgi.Requests())
	}
}
