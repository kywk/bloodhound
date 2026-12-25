# Bloodhound 架構

## 服務與索引

各服務的 [CI/CD](../examples/ci/README.md) 在同一版原始碼上建立程式關聯索引與可檢索的服務知識。Go 服務依使用者獲准的版本集合查詢，保留來源與未查明的位置。下圖描述已確認的責任邊界，開發狀態見[任務表](../tracking/tasks.md)。

```mermaid
flowchart LR
    CI["前後端 CI/CD"] --> CG["集中保存的 CodeGraph 索引"]
    CI --> KB["Raggle 版本化知識與檢索"]
    EN["各服務自行補充知識，可直連 LLM Gateway"] -.-> CI
    CD["CD 成功登記實際部署版本"] --> S
    RFC["SAP 模組與 RFC 契約"] --> S["操作與版本選取"]
    KB --> S
    UI["Web 變更案與多欄位輸入"] --> S
    S --> GO["Go 逐跳追蹤與組合判斷"]
    CG --> GO
    KB --> GO
    GO --> R["統計、路徑、證據與缺口"]
    GO --> AI["獲准的判讀資料"]
    AI --> LLM["後台指定的 LLM 端點"]
    AI -->|Bloodhound 主動經 A2A 送件| EXT["外部 Agent"]
    EXT -->|按需取證| MCP["Bloodhound MCP 工具"]
    AI --> CORGI["Corgi 已發布的 Agent"]
    LLM --> V["核對當下讀權、版本與引用"]
    EXT -->|A2A 判讀結果| V
    CORGI --> V
    V --> R
```

1. [伺服器邊界](../adr/0001-go-server.md)涵蓋查詢、分析、報告及背景工作。舊版不構成相容要求。
2. [版本化索引](../adr/0002-versioned-service-indexes.md)把搜尋候選和查證欄位用途分開。模型沒有找到候選時，仍要核對關聯與覆蓋範圍。
3. [SAP RFC 契約](../adr/0003-offline-rfc-contracts.md)與實際呼叫證據需逐一對應。模組名稱只用於選取，不能單獨證明下游相依。
4. [判定與 AI](../adr/0004-evidence-and-ai.md)分列。已知轉傳關係時，即使該跳的語意效果尚未確認，仍應沿映射往下查。
5. [AI 接入邊界](../adr/0005-ai-integration-boundaries.md)將 CI 的知識補充與變更案判讀分離。三種案件判讀方式均須綁定相同的原始案件、版本及授權範圍。
6. [部署與覆蓋範圍](../adr/0006-deployments-and-index-coverage.md)依實際生效時間決定版本。能否查到知識與是否部署分開表示。

### 兩條發布流程

被分析服務由[索引作業](../examples/ci/README.md)從固定 Git 版本產生每次建置的私有產物。Raggle 決定哪些資料可讀。選擇紀錄只決定同版的哪份 CI 清單可供比對。前端與後端均由自己的 CD 提供實際生效時間與下線時間。索引和 AI 作業失敗由該服務重試。

Bloodhound 由[專案管線](../../ci/README.md)建置，部署單位是 Go 執行檔、轉接器和參考工具。站點資料、Python 環境、索引與報告獨立保存。部署失敗時切回舊程式包，資料庫與部署事件保持原狀。

### 變更案判讀

Go 後端先保存原報告及每條路徑的證據，再準備包含新舊規則的判讀資料。原報告網址可查詢進度及結果。後端應能區分尚未送出、受理狀態不明、執行中、已完成、失敗與取消。沒有可驗證引用的結果不能變更原判定。

| 接入方式 | 已確認的介面責任 |
|---|---|
| 直連 LLM | 後台管理端點，伺服器送出獲准的資料並核對模型回覆。 |
| 外部 Agent | Bloodhound 是 A2A 用戶端，直接向外部 Agent 派工與查件。Bloodhound 另提供 MCP 伺服器讓受權的 Agent 讀取該案證據。 |
| Corgi | Go 消費端用受信任 Gateway 的 Workspace API Key，依 Project 與發布別名探索已配置的 Agent。核對可用狀態、名片簽章與輸入契約後，透過 A2A 1.0 送件，保存 messageId，取得 task.id 後依原身分查件並核對終態成果。 |

三種管道的通訊由 [Rudy](../adr/0007-rudy-for-ai-channels.md) 處理，涵蓋協定、連線限制、名片簽章、執行回條與查回。`internal/ai` 只轉換設定、核對成果結構並對應狀態。Corgi 的成果須有有效回條才採用。未收到任務 ID 時，Corgi 依原訊息識別碼查回，查無時保留待查。Corgi 的 API Key 僅提供 Agent 呼叫權，Bloodhound 仍須獨立核對報告和證據讀權。

## 執行中的元件

| 元件 | 職責 |
|---|---|
| [main.go](../../main.go)、[web](../../web/) | Go 內嵌靜態 HTML、CSS 與 JavaScript，使用同源 HTTP API。 |
| [internal/site](../../internal/site/) | 站點驗證、操作目錄、報告與設定、背景判讀、任務恢復、MCP 取證及選用的 Agent 呼叫關係查詢。 |
| [adapters](../../adapters/README.md) | 在獲准的版本上透過 Raggle Python client 查詢，核對同版 CodeGraph、來源及補充映射。 |
| [internal/impact](../../internal/impact/) | 依變更種類、欄位方向和使用證據逐跳分析，保留組合檢查與停止原因。 |
| [internal/ai](../../internal/ai/) | [三種判讀管道](../guides/providers.md)的設定轉換、成果核對與狀態對應，通訊交由 Rudy。 |

每次查詢依[站點設定](../guides/site.md)合併可讀的離線契約和知識庫操作。搜尋以欄位字面比對與 Raggle 命中結果協助選取。分析時重新載入完整可讀關聯，以免搜尋排名截掉下游。Docker 或 SAP 連線都不是 Go 伺服器的必要條件。

網站使用原生 ES 模組。變更案與目錄選取在 [app.js](../../web/app.js)，查詢時間和版本由 [scope.js](../../web/scope.js) 處理。[report.js](../../web/report.js) 管理固定報告、證據與判讀進度，[paths.js](../../web/paths.js) 負責路徑搜尋、分頁和逐跳內容。[settings.js](../../web/settings.js) 處理管理者設定。三種清單共用 [ui.js](../../web/ui.js) 的分頁元件。分頁只限制當下建立的畫面元素，搜尋和統計仍涵蓋本案全部路徑。

### 逐跳追查

1. 以提供端操作、版本、方向及欄位路徑為起點。非新增變更未命中契約時，將使用者補述列為待確認。依序檢查每個消費端版本的實際讀取、改名、解析及轉傳。
2. 有映射便沿目標欄位往下查。每個分支自行檢查祖先，遇到回呼停止，保留其他分支進入同一功能的不同證據。每案最多展開 16 層、1,000 條路徑、檢查 100,000 筆邊，超限明列缺口。
3. 以同版操作中的共同用途群組串起不同變更，另列待核對的組合效果。服務、API 和功能只計算有影響路徑的終點，各自去重。轉傳計入輸出影響，執行錯誤需要額外證據。

### 架構探索

唯讀頁面，將同一份有權讀取的目錄轉為呼叫圖。[graph.go](../../internal/site/graph.go) 轉換方向並聚合關係，[explore.js](../../web/explore.js) 管理目錄、清單與明細，[graph-model.js](../../web/graph-model.js) 在瀏覽器走訪，[graph-view.js](../../web/graph-view.js) 繪製 3D 圖。使用者展開單一操作時，[internals.py](../../adapters/internals.py) 先核對操作讀權與 `source_users`，再走訪同版 CodeGraph 的方法呼叫。選用的 Agent 查詢以綁定的讀者身分走訪同一份圖，規則由 [walk.go](../../internal/site/walk.go) 比照頁面。資料流、契約與元件責任見[架構探索設計](architecture-explorer.md)，開發狀態見[任務表](../tracking/tasks.md)。

### 保存與授權

單程序以專案私有 JSON 保存設定與報告，四個背景工作者處理判讀。送件前保存執行狀態，已取得任務 ID 時立即保存。重啟只接續排隊中的案件、查詢已知任務，或依原訊息識別碼查回 Corgi 任務。無法核對受理結果時，保留「受理狀態不明」，不重送。

取用報告、AI 送件與寫入判讀、MCP 讀取都會重新核對案件身分和固定版本。重新分析所得的路徑或引用證據與原報告不符時停止提供。部署時間查詢的缺口保留原案紀錄。AI 結果須引用本案的一筆以上證據，並包含一至五項驗證步驟。
