# 設定案件判讀管道

Bloodhound 後端主動把一份已授權的案件資料送往選定的服務。外部 Agent 的工作由 Bloodhound 透過 A2A 發起。Agent 如需另查證據，須另取得 MCP 讀權。送件失敗時保留原報告與所選管道。

本頁適用於網站案件。前後端服務建置時的摘要與關鍵字提案由 [CI 自行呼叫模型](../examples/ci/README.md#ai-補充檢索資料)，使用獨立的設定與憑證。

## 基底網址與金鑰

以下是三筆獨立的 `ai.Provider` 範例。網址保留部署前綴，尾端斜線可省略。

```json
[
  {"mode":"llm","url":"https://models.example.invalid/gw","model":"demo-chat","keyEnv":"BH_MODEL_KEY","timeout":60},
  {"mode":"a2a","url":"https://agent.example.invalid/review/http/v1","keyEnv":"BH_AGENT_KEY","timeout":90},
  {"mode":"corgi","url":"https://gateway.example.invalid/gw","project":"demo","alias":"review","keyEnv":"BH_WORKSPACE_KEY","timeout":120}
]
```

| 模式 | `url` 填法與實際請求 | `ai.Test` 的範圍 |
|---|---|---|
| `llm` | 填服務根網址，省略 `/v1`。後端 POST 至 `/v1/chat/completions`，使用指定的 `model` 與 [JSON 物件模式](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)。 | 送出一次不含案件的簡短模型請求，可能計費。 |
| `a2a` | 填 [A2A 1.0 HTTP+JSON](https://a2a-protocol.org/v1.0.0/specification/#11-httpjsonrest-protocol-binding) 介面完整基底。若介面含 `/v1` 就一併填入。後端直接接上 `/message:send` 或 `/tasks/{id}`。 | GET `/tasks?pageSize=1`，只檢查清單格式。若目標不開放 ListTasks，此項會失敗。 |
| `corgi` | 填 Gateway 根網址，省略 `/v1`。先 GET `/v1/projects/{project}/agents/{alias}`，再走同一個 Gateway 的 `/v1/projects/{正式 ID}/agents/{alias}/http/v1` 介面。 | 只探索指定別名並檢查發布狀態、網址與輸入契約。實際送件還須有呼叫權。 |

站點須先核准完整目的網址與 `keyEnv` 的對應。此欄只填伺服器環境變數名稱，後端讀取值後以 Bearer 送出。免認證的直連模型或外部 Agent 可省略此欄。Corgi 必須使用獲准存取該 Project 及別名、具有 `discover` 和 `invoke` 的 Workspace API Key。可用 ID 或 slug 探索，長期工作建議固定使用正式 ID。

使用 HTTPS。僅明列的 `localhost` 或 loopback IP 可用 HTTP 做隔離測試。私有 IP 預設封鎖，站點核對內網 HTTPS 網址與金鑰後，由部署端在[站點設定](site.md)對應的 `destinations` 項目加上 `"private":true`。後台無權更改此項。連線時再次檢查解析所得的 IP。禁止網址內的帳密、查詢字串、片段、跳脫路徑與重新導向。用戶端直接連線，不讀取環境代理設定。

## 送件與回覆

呼叫端先保存案件、版本、原身分、所選設定及本次唯一的 `messageID`，再呼叫 `ai.Run(ctx, p, messageID, packet, "", saveTask)`。以下為合成的 `packet`。

```json
{
  "reportId": "report-1",
  "changes": [{"field":"amount","before":"元","after":"分"}],
  "operation": "orders:GET /orders/{id}", "version": "2.1.0", "gaps": [],
  "paths": [{"status":"affected","changes":[0],"reason":"顯示金額","hops":[
    {"service":"orders","operation":"GET /orders/{id}","version":"2.1.0","field":"amount","use":"上游變更"},
    {"service":"portal","operation":"明細","version":"3.0.0","field":"amount","use":"畫面顯示","evidenceId":"e1"}
  ]}],
  "evidence": [{"id":"e1","service":"portal","version":"3.0.0","file":"Order.vue","line":7,"excerpt":"{{ order.amount }}"}]
}
```

直連模型將整包 JSON 放在使用者訊息。兩種 Agent 均由 Bloodhound 發出 POST，帶 `A2A-Version: 1.0` 與 `Content-Type: application/a2a+json`。訊息使用 `ROLE_USER`、原 `messageId` 和單一 `parts[0].data`，內容就是上面的物件。外部 Agent 啟用 [MCP 取證](site.md#外部-agent-補查證據)時會另附 `mcpGrant`。請事先讓 Agent 接受此契約並產生下列格式。

```json
{
  "explanation": "若顯示端仍按元呈現，金額將放大一百倍。",
  "evidenceIds": ["e1"],
  "verification": ["以 125 分重播，確認畫面顯示 1.25 元。"]
}
```

Corgi 新送件只接受 `status=available`。發布時設定 `businessContractSchema.type` 為 `object`，例如 `{"type":"object","required":["reportId","changes","paths","evidence"]}`。後端預檢必要欄位、頂層型別與額外欄位限制。巢狀規則由 Gateway 檢查。

直連模型從 `choices[0].message.content` 取 JSON。Agent 可直接回傳 `message.role=ROLE_AGENT` 的訊息，或回傳 `task`。完成的 Task 須有單一 artifact。訊息或 artifact 均只含一個 Part，使用 `data` 物件或 `text` 內的純 JSON。後端不下載外部附件。呼叫端取得原始 JSON 後，仍須按原報告、版本及當下讀權逐一核對引用。

## 逾時、重啟與查件

- `timeout` 以秒計，預設 60 秒，最大 3600 秒。探索、送件及輪詢共用期限，並受上層 context 限制。封包及每次 HTTP 請求、回應本文各限 2 MiB。
- 收到 `task.id` 時會先同步呼叫 `saveTask(id)`，即使已完成也會保存。重啟時將同一 ID 傳入 `existingTask`，沿用原身分與管道。此時只查件，可省略封包。已知任務不再 POST。
- `errors.Is(err, ai.ErrCanceled)` 表示外部已回報取消。取消本機 context 只會停止等待。拒絕、失敗、需要補件或額外授權時停止輪詢。
- 若送件回應遺失且尚有時間，Corgi 會用原 Gateway 的 JWKS 驗證單一 Ed25519 名片簽章，核對 HTTP 介面及 `recovery/v1` 宣告。依原訊息鍵查得唯一任務後，先保存 ID，再查完整成果。此處未請求或驗證執行回條。
- `errors.Is(err, ai.ErrUncertain)` 表示受理或執行結果仍未確認。保留原識別碼，已知任務可繼續查詢，未取得 ID 時留待對帳。不要重送、換新鍵或切換服務。

## 驗證方式

`ai.Validate(p)` 只檢查設定。使用 `ai.Test(ctx, p)` 驗證連線後，再用合成案件確認實際呼叫與引用。不要記錄金鑰、原始封包、回應本文或任務內容。

單元測試採用 Go 標準庫的 `httptest` 和合成資料。先確認隔離副本、Go 快取與暫存目錄都在 `~/workspace/` 下，再從副本根目錄執行 `go test ./internal/ai`。案例涵蓋三管道送件、正式 ID 與部署前綴、重啟查件、回應遺失、取消、跨來源拒絕與回應上限。
