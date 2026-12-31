# 設定案件判讀管道

[English](../en/guides/providers.md) | 繁體中文

Bloodhound 後端主動把一份已授權的案件資料送往選定的服務，三種管道的通訊由 [Rudy](../adr/0007-rudy-for-ai-channels.md) 處理。外部 Agent 的工作由 Bloodhound 透過 A2A 發起。Agent 如需另查證據，須另取得 MCP 讀權。不經案件、直接查詢呼叫關係的 Agent 使用[另一組憑證](agents.md#agent-查詢呼叫關係)。送件失敗時保留原報告與所選管道。

本頁適用於網站案件。前後端服務建置時的摘要與關鍵字提案由 [CI 自行呼叫模型](../examples/ci/README.zh-TW.md#ai-補充檢索資料)，使用獨立的設定與憑證。

## 基底網址與金鑰

以下是三筆獨立的 `ai.Provider` 範例。網址保留部署前綴，尾端斜線可省略。

```json
[
  {"mode":"llm","url":"https://models.example.invalid/gw","model":"demo-chat","keyEnv":"BH_MODEL_KEY","timeout":60},
  {"mode":"a2a","url":"https://agent.example.invalid/review/http/v1","keyEnv":"BH_AGENT_KEY","timeout":90},
  {"mode":"corgi","url":"https://gateway.example.invalid/gw","project":"prj_demo","alias":"review","keyEnv":"BH_WORKSPACE_KEY","timeout":120}
]
```

| 模式 | `url` 填法與實際請求 | `ai.Test` 的範圍 |
|---|---|---|
| `llm` | 填服務根網址，省略 `/v1`。後端 POST 至 `/v1/chat/completions`，使用指定的 `model` 與 [JSON 物件模式](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)。 | 讀取 `/v1/models`，不推論。不核對清單是否含指定模型。端點沒有模型清單時明確回報，不改用試跑。 |
| `a2a` | 填 [A2A 1.0 HTTP+JSON](https://a2a-protocol.org/v1.0.0/specification/#11-httpjsonrest-protocol-binding) 介面完整基底。若介面含 `/v1` 就一併填入。後端直接接上 `/message:send` 或 `/tasks/{id}`。 | 讀取同源的 `/.well-known/agent-card.json`，核對名片列有設定的介面網址與 HTTP+JSON 1.0。不送件、不查任務。 |
| `corgi` | 填 Gateway 根網址，省略 `/v1`。`project` 填正式 ID。先探索別名並驗證名片簽章，再走同一個 Gateway 的 `/v1/projects/{project}/agents/{alias}/http/v1` 介面。 | 核對別名、發布狀態、名片簽章與目的地，並確認已設定輸入契約。實際送件還須有呼叫權。 |

連線測試不影響能否儲存設定。送件、查件與接續都不讀外部 Agent 的名片，因此沒有名片的 Agent 雖然測試失敗，仍可儲存設定並正常使用。請改以合成案件確認。

站點須先核准完整目的網址與 `keyEnv` 的對應。此欄只填伺服器環境變數名稱，後端讀取值後以 Bearer 送出。免認證的直連模型或外部 Agent 可省略此欄。Corgi 必須使用獲准存取該 Project 及別名、具有 `discover` 和 `invoke` 的 Workspace API Key。`project` 必須是正式 ID，填 slug 會在送件前遭拒。

使用 HTTPS。僅明列的 `localhost` 或 loopback IP 可用 HTTP 做隔離測試。私有 IP 預設封鎖，站點核對內網 HTTPS 網址與金鑰後，由部署端在[站點設定](configuration.md)對應的 `destinations` 項目加上 `"private":true`。後台無權更改此項。核准範圍為 RFC 1918 與 `fc00::/7`，不含 loopback。連線時再次檢查解析所得的 IP，`100.64.0.0/10`、中繼資料服務及測試網段等特殊位址一律拒絕。主機名稱不可含底線。禁止網址內的帳密、查詢字串、片段、跳脫路徑與重新導向。用戶端直接連線，不讀取環境代理設定。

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

直連模型將整包 JSON 放在使用者訊息。兩種 Agent 均由 Bloodhound 發出 POST，帶 `A2A-Version: 1.0` 與 `Content-Type: application/a2a+json`。訊息使用 `ROLE_USER`、原 `messageId` 和單一 `parts[0].data`，內容就是上面的物件。外部 Agent 啟用 [MCP 取證](agents.md#外部-agent-補查證據)時會另附 `mcpGrant`。請事先讓 Agent 接受此契約並產生下列格式。

```json
{
  "explanation": "若顯示端仍按元呈現，金額將放大一百倍。",
  "evidenceIds": ["e1"],
  "verification": ["以 125 分重播，確認畫面顯示 1.25 元。"]
}
```

Corgi 新送件只接受 `status=available`。發布時設定 `businessContractSchema.type` 為 `object`，例如 `{"type":"object","required":["reportId","changes","paths","evidence"]}`。後端在送件前以完整 JSON Schema 驗證封包，不符即不送件。沒有契約的目標仍可送件，但連線測試會回報失敗。名片必須通過 Gateway 公鑰驗證，並宣告執行回條。

直連模型從 `choices[0].message.content` 取 JSON，`finish_reason` 須為 `stop`。Agent 可直接回傳 `message.role=ROLE_AGENT` 的訊息，或回傳 `task`。成果使用單一 `data` 物件，或整份文字為純 JSON。外部 Agent 可在 `data` 之外另附文字，只採用唯一的 JSON。Corgi 成果只能是單一 `data`，且執行回條須有效。後端不下載外部附件，並在本機核對欄位與型別。呼叫端取得原始 JSON 後，仍須按原報告、版本及當下讀權逐一核對引用。

## 逾時、重啟與查件

- `timeout` 以秒計，預設 60 秒，最大 3600 秒。探索、送件及輪詢共用期限，並受上層 context 限制。封包及每次 HTTP 回應本文（解壓後）各限 2 MiB。
- 收到 `task.id` 時會先同步呼叫 `saveTask(id)`，即使已完成也會保存。重啟時將同一 ID 傳入 `existingTask`，沿用原身分與管道。此時只查件，可省略封包。已知任務不再 POST。
- 探索、查件與取得公鑰遇到暫時性錯誤時，最多額外重試兩次。推論與送件只送一次。
- `errors.Is(err, ai.ErrCanceled)` 表示外部已回報取消。取消本機 context 只會停止等待。拒絕、失敗、需要補件或額外授權時停止輪詢。
- 若送件回應遺失且尚有時間，Corgi 會依原訊息識別碼向原 Gateway 查回，保存 ID 後再等待。重啟時若只有 `running` 狀態而沒有任務 ID，以 `ai.Recover` 做同樣的查回。查無時仍為未確認。模型與外部 Agent 沒有這項能力。
- `errors.Is(err, ai.ErrReceipt)` 表示 Corgi 任務已完成，但執行回條遺失、無效或無法驗證。報告標為 `invalid`，不採用成果，也不重送。
- `errors.Is(err, ai.ErrUncertain)` 表示受理或執行結果仍未確認。保留原識別碼，已知任務可繼續查詢，未取得 ID 時留待對帳。不要重送、換新鍵或切換服務。
- 送件後收到重新導向、模型回覆缺少 `finish_reason`、回應過大或格式無法辨識，都視為結果不明，報告標為 `uncertain`。

## 驗證方式

`ai.Validate(p)` 只檢查設定。使用 `ai.Test(ctx, p)` 驗證連線後，再用合成案件確認實際呼叫與引用。不要記錄金鑰、原始封包、回應本文或任務內容。

單元測試以 Rudy 的 `rudytest` 模擬三種來源，故障案例另用標準庫 `httptest`，只含合成資料。先確認隔離副本、Go 快取與暫存目錄都在 `~/workspace/` 下，再從副本根目錄執行 `go test ./internal/ai`。案例涵蓋三管道送件、零推論的連線測試、名片與回條驗證、重啟查件、回應遺失、取消、位址限制與回應上限。
