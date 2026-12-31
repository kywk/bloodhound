# 架構探索設計

[English](../en/architecture/architecture-explorer.md) | 繁體中文

[架構總覽](overview.md) · [規格](../requirements/architecture-explorer.md) · [任務分工](../tracking/architecture-explorer.md) · [ADR 0008](../adr/0008-architecture-explorer.md) · [ADR 0009](../adr/0009-internal-call-visibility.md)

跨服務圖、內部圖與選配的 Agent 查詢皆已實作。狀態見[任務表](../tracking/tasks.md)。介面若需變更，先改本文件再改程式。

## 資料流

```mermaid
flowchart LR
    UI["架構探索頁"] -->|"GET /api/graph"| GO["Go 服務"]
    UI -->|"展開單一操作：GET /api/graph/internals"| GO
    GO --> AUTH["站點身分與專案權限"]
    AUTH --> LOAD["既有目錄載入與版本選取"]
    LOAD --> SRC["離線契約與對照"]
    LOAD --> AD["Raggle 轉接器"]
    AD --> RG["Raggle 版本化知識"]
    LOAD --> PROJ["轉為呼叫方向、判定依據、聚合"]
    PROJ --> UI
    AUTH --> INT["內部圖查詢"]
    INT --> AD2["Raggle 轉接器 internals"]
    AD2 --> READ["核對操作讀權與 source_users"]
    READ --> CG["同版 CodeGraph"]
    CG --> INT
    INT --> UI
    UI -->|"帶入操作與版本"| CASE["變更案"]
```

```mermaid
sequenceDiagram
    actor U as 使用者
    participant W as 架構探索頁
    participant G as Go 服務
    participant A as 轉接器
    participant R as Raggle
    participant C as 同版 CodeGraph
    U->>W: 開啟頁面或分享連結
    W->>G: GET /api/graph（環境、時間、版本）
    G->>A: 既有目錄查詢
    A->>R: 依使用者身分讀取
    R-->>A: 可讀操作與關聯
    A-->>G: operations、edges、gaps
    G-->>W: nodes、links、gaps
    U->>W: 切換起點、方向、深度
    Note over W: 在瀏覽器走訪，不再請求
    U->>W: 展開內部方法
    W->>G: GET /api/graph/internals
    G->>A: view=internals
    A->>R: 重新核對操作讀權並取得證據
    A->>A: 核對 source_users 與產物雜湊
    A->>C: 從入口方法往下走訪
    A-->>G: 狀態、節點與關係
    G-->>W: available、restricted 或 unavailable
```

## 元件責任

Go 將目錄投影為跨服務圖。轉接器提供關聯標記與授權後的內部圖。瀏覽器負責走訪與顯示。`relation` 僅用於探索，不得進入分析結果，以免原報告重驗失敗。

## 跨服務圖契約

`GET /api/graph` 接受 `environment`、`at`、`versions`，格式與錯誤處理同 `GET /api/catalog`。搜尋由瀏覽器處理，`query` 不篩選回應。下例只保留兩個節點並重編索引。

```json
{
  "project": "demo", "user": "demo", "demo": true,
  "environment": "demo", "environments": ["demo"],
  "at": "2026-12-25T00:00:00Z",
  "nodes": [
    {"id": "sap:SD:Z_DEMO_ORDER", "service": "ERP-demo", "protocol": "sap",
     "module": "SD", "name": "Z_DEMO_ORDER", "version": "2026.12"},
    {"id": "orders:GET /orders/{id}", "service": "orders", "protocol": "http",
     "name": "GET /orders/{id}", "version": "2.1.0"}
  ],
  "links": [
    {"caller": 1, "callee": 0, "basis": "call", "siteCount": 6,
     "sites": [{"file": "OrderClient.java", "line": 2}, {"file": "OrderClient.java", "line": 3},
               {"file": "OrderClient.java", "line": 4}, {"file": "OrderClient.java", "line": 5},
               {"file": "OrderClient.java", "line": 6}, {"file": "OrderClient.java", "line": 7}]}
  ],
  "gaps": []
}
```

- `caller` 與 `callee` 是 `nodes` 的索引。節點以 `id` 加 `version` 唯一。節點依服務、名稱、版本、ID 排序，關係依呼叫端、被呼叫端排序，讓相同資料得到相同回應。
- `sites` 依檔案、行號、符號去重並排序，每條最多 20 筆，`siteCount` 保留去重後的總數。
- 不回傳欄位與節錄。空集合回傳 `[]`。有缺口時另附同序的 [`gapCodes`](../guides/api.md#句子代碼)，內部圖相同。
- 呼叫端與被呼叫端數量由前端依不重複的對端節點計算。

### 關係判定

轉接器在每條邊加上 `relation`。

| Raggle 關聯 | `relation` | 呼叫圖 |
|---|---|---|
| `uses`、`call` | `call` | 直接呼叫 |
| `forward`、`derive`、`validate`、`read`、`deserialize` | `flow` | 沒有 `call` 時列為推論 |
| `supplies` | `supply` | 不畫。它表示回應欄位可供給另一操作的參數，兩端不互相呼叫 |
| 靜態對照未填 | 空值 | 視為 `call`，因對照中的消費端定義為呼叫者 |

1. 以 `To`＋`Version` 為呼叫端、`From`＋`Upstream` 為被呼叫端。`Upstream` 空白時，連到所有選取的提供端版本。
2. 排除 `supply` 後，依呼叫端與被呼叫端聚合。
3. 組內有一筆 `call` 且有 `file` 及正行號或符號時，`basis` 為 `call`。其他情況為 `inferred`。
4. 被呼叫端不在選取範圍時不建立虛構節點，加入一則缺口「部分呼叫的提供端不在目前範圍內」。

`knowledge.read` 目前會移除與具體用途同位置的通用邊。若被移除的是 `call`，須把 `call` 標記轉給同位置保留的邊，否則直接呼叫會被降為推論。不得因此多保留一條邊，以免改變既有影響分析。

## 內部圖契約

`GET /api/graph/internals` 接受 `service`、`operation`、`version`、`protocol`，四項皆必填。`protocol` 為 `http` 或 `ui`。通過身分驗證後，參數錯誤回傳 400，其餘以 200 和 `state` 表示。下例節錄訂單入口及第一條呼叫，完整示範見[內部圖](../../fixtures/go-demo/internals.json)。

```json
{
  "state": "available", "entry": 0, "truncated": false,
  "nodes": [
    {"name": "demo::OrderController::get", "kind": "method", "file": "OrderController.java", "line": 7, "endLine": 9},
    {"name": "demo::OrderService::load", "kind": "method", "file": "OrderService.java", "line": 4, "endLine": 4}
  ],
  "links": [{"caller": 0, "callee": 1, "basis": "call", "lines": [8]}],
  "gaps": []
}
```

| `state` | 條件 | 內容 |
|---|---|---|
| `available` | 已核對讀權、同版索引及入口 | 節點與關係 |
| `restricted` | 可讀操作，但使用者不在 `source_users` | 空集合，不透露索引是否存在 |
| `unavailable` | 操作不可讀、非轉接器服務、索引缺少或不符、入口無法定位、查詢失敗 | 空集合與不含內部細節的缺口 |

Go 以 stdin 送出下列請求，沿用既有命令、45 秒期限與錯誤遮蔽。沒有 `view` 的請求行為不變。

```json
{"view":"internals","project":"demo","user":"reader","service":"demo-orders","operation":"demo-orders:GET /orders/{id}","version":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","protocol":"http"}
```

處理順序固定如下，前一步未通過就停止。

1. 核對服務在站點清單、版本為完整 SHA。
2. 以 Raggle `get` 用讀者身分讀取該版操作。HTTP 對應 `operation`，前端功能對應 `feature`。
3. 核對 `source_users`。未通過回傳 `restricted`，此時尚未開啟建置產物。
4. 以 `bundle_for` 核對清單、快照及 CodeGraph 雜湊。
5. 由操作證據的 `file`、`line` 定位入口。取包含該行的最小 `method` 或 `function`，其次為 `component`，最後為 `file`。略過沒有行號的 OpenAPI 證據與 ID 含 `:call-scan:` 的證據，後者是呼叫端位置。多筆證據指向不同入口時回傳 `unavailable`。
6. 沿 `edges.kind = 'calls'` 由呼叫端往下走訪，最多 8 層、300 個節點、1,000 條關係。超限時 `truncated` 為真。

- `provenance` 為空時 `basis` 為 `call`，有值時為 `inferred`。已用 CodeGraph 1.6.7 確認介面實作與 Vue 事件會標為 `heuristic`。
- 不得以 CodeGraph 的 `route` 名稱對應操作。實測 Spring route 不含類別層級的路由前綴。
- 只回傳相對路徑。遇到絕對路徑或 `..` 時捨棄該節點並列缺口。不回傳 docstring、簽章、節錄或 CodeGraph ID。
- 同一對節點的多個呼叫行合併於 `lines`。

前端以跨服務關係的 `sites` 比對內部節點的檔案與行號範圍，取最小範圍連到下游 API。比不到的位置或 `siteCount` 超過 `sites` 的部分，列為「未能定位的對外呼叫」，並保留起點到該 API 的原線。

展開只適用於起點。入口方法接在起點之後，其他方法依走訪層數往右排列，被呼叫端再往右移。畫面沿用 300 個節點、1,000 條關係的上限，優先保留內部方法。收合、更換起點或重新載入時丟棄內部資料，再次展開會重新核對讀權。

示範模式改讀 `fixtures/go-demo/internals.json`，內容為以操作 ID 與版本查找的合成回應。未收錄者回傳 `unavailable`。

## 前端

| 檔案 | 責任 |
|---|---|
| `web/explore.html`、`web/explore.css` | 頁面結構與深色主題 |
| `web/explore.js` | 載入、網址狀態、搜尋、列表與明細 |
| `web/explore-parts.js` | 無狀態的標籤、表格列、來源與清單文字 |
| `web/graph-model.js` | 純函式：索引、走訪、服務彙總、內外銜接。不接觸 DOM |
| `web/graph-view.js` | 佈局、投影、繪製、點選與鏡頭 |

### 狀態與網址

網址參數為 `environment`、`at`、`versions`、`service`、`focus`、`version`、`direction`、`depth`、`view`。複製連結時寫入伺服器回傳的 `at`，讓其他人看到同一時間點。內部圖展開狀態不寫入網址。

- 未指定起點時顯示服務總覽。節點為服務，線為彙總的跨服務關係。服務內的操作互呼叫只在明細計數。
- 點服務後顯示該服務的操作與直接對端。點操作後以它為起點。
- 正向走被呼叫端，反向走呼叫端。雙向是兩次走訪的聯集，不在途中改變方向，避免把共用上游的無關 API 全部帶入。候選關係包含所有已納入節點之間的連線，仍受顯示上限約束。
- 預設雙向、深度 3，可調 1 至 8。每次最多顯示 300 個節點、1,000 條關係，依廣度優先保留。同層先走被呼叫端再走呼叫端。依節點納入順序列出各自的對外關係。恰好 1,000 條時維持原順序，超過時按兩端較遠者的絕對層數由近到遠取前 1,000 條，同距離保留原順序。標示深度或數量截斷。
- 「建立變更案」導向 `/?environment=…&at=…&versions=…&operation=…&version=…`，以 `versions` 固定該操作的服務版本。工作台載入後選取該操作。前端功能不能作為變更起點，按鈕停用並說明原因。

### 3D 圖

- 使用 Canvas 2D 與透視投影。起點置中，呼叫端在左、被呼叫端在右，X 軸依帶正負號的深度分層，Y、Z 軸以固定次數的斥力與引力計算。初始位置由節點 ID 的雜湊決定，相同輸入得到相同佈局。
- 起點為金色並帶雙環與金色標籤。服務以圖例配色，超過 8 個時其餘共用中性色，線沿用呼叫端服務的顏色。HTTP 與服務為球體、SAP 為菱形、前端為圓角方塊、內部方法為小圓點。節點大小隨畫面內的關係數增加。直接呼叫為實線，推論為虛線，皆有箭頭。
- 節點以預先繪製的光澤與光暈貼圖呈現，遠處節點較暗。背景星點與左下角的方向標記隨視角轉動，標記指出被呼叫端的方向。
- 畫布填滿中央區域，標題、圖例與視角工具浮在上方。目錄與明細可各自收合。
- 拖曳旋轉、右鍵或 `Shift` 拖曳平移、滾輪縮放、點選看明細、雙擊改為起點。提供自動旋轉、暫停流向、放大、縮小、聚焦與重設按鈕。
- 標籤依起點、已選取、鄰近、距離排序，依序嘗試節點下方、上方與兩側，仍重疊時隱藏後者。
- 光點沿線由呼叫端移向被呼叫端，可隨時暫停。超過 300 條關係時只顯示選取節點的流向。暫停且未自動旋轉時，僅在互動、轉場或尺寸變更時重繪。`prefers-reduced-motion` 時取消轉場、流向與自動旋轉。
- Canvas 提供包含節點與關係數的可存取名稱。所有內容都可由清單檢視取得。寬度 900 px 以下只顯示清單，不提供圖與切換按鈕。600 px 以下欄名與值逐筆配對，複製連結與導覽同列，深度按鈕為 40 px。網址中的 `view` 保留給較寬的畫面使用。
- 300 個節點、1,000 條關係下，以驗收主機量測首次佈局與繪製，目標中位數 200 ms 內，拖曳重繪目標中位數 16.7 ms 內。未達標時記錄實測值並降低顯示上限。

圖例旁固定顯示「沒有線不代表沒有呼叫。動態呼叫與未索引的服務可能缺漏。」

## Agent 查詢（第三批，選配）

專案新增選填的 `explorer`，內含 `keyEnv` 與 `user`。金鑰環境變數不得與站點代理、案件 MCP、判讀目的地或其他專案的 `explorer` 共用，違反時站點設定無效。`user` 必須在 `readers`，否則端點回傳 401，但不影響網站。如此移除讀者時只會關閉該專案的 Agent 查詢。端點為 `/mcp/{project}/explore`，每次呼叫以該使用者重新載入目錄。

| 工具 | 輸入 | 輸出 |
|---|---|---|
| `search_operations` | `query`、選填 `environment`、`at` | 最多 50 筆操作、直接對端數、總數與缺口 |
| `trace_calls` | `operation`、`version`、選填 `direction`、`depth`、`environment`、`at` | 與畫面同規則的節點、關係、缺口與上限狀態 |

- 搜尋規則與頁面相同，只比對操作識別碼、名稱、服務、模組與版本，不搜尋欄位。
- `direction` 預設 `both`，`depth` 預設 3，範圍 1 至 8。超出範圍時回傳錯誤，不自動修正。
- 兩個工具都回傳實際採用的 `environment` 與 `at`。將它們帶入 `trace_calls`，才能追查搜尋時看到的版本。
- `links` 的 `caller`、`callee` 是該次回應 `nodes` 的索引。`nodes` 的 `level` 為負值時在呼叫端，正值時在被呼叫端。
- 走訪在 Go 的 [walk.go](../../internal/site/walk.go) 與瀏覽器的 [graph-model.js](../../web/graph-model.js) 各有一份。測試以相同的合成圖逐一比對節點、關係、順序與上限狀態，兩者須一起修改。

不提供內部方法、欄位與節錄，也不能指定候選版本。未設定 `explorer` 時端點回傳 401，示範模式亦同。既有案件取證端點與授權不變。

## 安全與失敗處理

| 情境 | 行為 |
|---|---|
| 身分或專案不符 | 401，沿用站點驗證 |
| 環境、時間或版本格式錯誤 | 400，保留目前畫面並可重試 |
| 轉接器逾時或撤權 | 不顯示先前資料的新操作結果，列出通用錯誤 |
| 較舊的回應晚到 | 捨棄，以最後一次請求為準 |
| 內部圖受限或不可用 | 保留跨服務圖，只在明細說明 |
| 來源文字含標記 | 以文字節點呈現，不插入 HTML |

日誌不得記錄操作名稱、檔案、方法或使用者查詢。
