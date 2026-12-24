# 架構探索任務分工

[規格](../requirements/architecture-explorer.md) · [設計](../architecture/architecture-explorer.md) · [任務表](tasks.md) · [交接](handoff/architecture-explorer.md)

## 批次與相依

```mermaid
flowchart LR
    subgraph B1["第一批：API 列表與跨服務圖"]
        T24["BH-24 圖資料 API"]
        T25["BH-25 列表與清單"]
        T26["BH-26 3D 圖"]
        T27["BH-27 第一批驗收"]
        T24 --> T27
        T25 --> T26 --> T27
    end
    subgraph B2["第二批：服務內部圖"]
        T28["BH-28 轉接器內部圖"]
        T29["BH-29 Go 端點與示範資料"]
        T30["BH-30 內部展開"]
        T31["BH-31 第二批驗收"]
        T28 --> T31
        T29 --> T30 --> T31
    end
    subgraph B3["第三批：選配"]
        T32["BH-32 Agent 查詢"]
    end
    T27 --> T28
    T27 --> T29
    T27 --> T32
```

每批都可單獨交付。第二批未完成時，畫面不得出現無法使用的展開按鈕。第三批須由使用者另行確認後開工。

BH-24 與 BH-25 可依固定契約平行進行。BH-25 先以攔截的合成回應開發，BH-24 完成後改接真實端點。BH-28 與 BH-29 同理。同一檔案同時只由一項任務修改。

## 第一批

### BH-24 圖資料 API

- **範圍**　`internal/impact/model.go`、`internal/site/graph.go`、`internal/site/server.go` 及測試，`adapters/knowledge.py` 及測試。
- **工作**　加入 `relation` 標記與通用邊的標記轉移。新增 `GET /api/graph`，依[關係判定](../architecture/architecture-explorer.md#關係判定)轉換與聚合。
- **驗收**　案例 O、P、Q、R、T 由 HTTP 測試涵蓋。無身分、跨專案與撤權測試比照目錄。修改前後，同一組合成變更案的報告內容扣除 ID 與建立時間後相同。

### BH-25 API 列表與清單檢視

- **範圍**　`web/explore.html`、`web/explore.css`、`web/explore.js`、`web/graph-model.js`，以及 `web/index.html`、`web/app.js` 的導覽與帶入操作。
- **工作**　搜尋、篩選、排序、分頁、明細、服務總覽的清單形式、網址狀態、複製連結、建立變更案。走訪邏輯集中於 `graph-model.js`。
- **驗收**　案例 S、T、Y、Z 及使用情境 1 至 7、23 至 26。5,000 筆操作的列表每頁最多建立 20 列。

### BH-26 3D 呼叫圖

- **範圍**　`web/graph-view.js`，並於 `web/explore.*` 接入。
- **工作**　佈局、投影、鏡頭、標籤、圖例、點選與縮減動態效果。
- **驗收**　使用情境 8 至 17。圖與清單的節點、關係數一致。依[效能目標](../architecture/architecture-explorer.md#3d-圖)記錄量測值與截圖。

### BH-27 第一批驗收

- **範圍**　`tests/web_smoke.py`、`tests/web_scale.py`、使用指南與驗收紀錄。
- **工作**　四種既有寬度的瀏覽器重播、鍵盤操作、大型資料量測、既有工作台回歸。更新 `docs/guides/site.md` 的 API 表、`README.md` 的試跑說明與 `docs/architecture/overview.md` 的元件說明。
- **驗收**　[成果驗收](../../.agent-rules/verification.md)的共同檢查與網站項目通過，並新增 `docs/tracking/devlog/architecture-explorer.md`。

## 第二批

### BH-28 轉接器內部圖

- **範圍**　`adapters/internals.py`、`adapters/knowledge.py` 的分派、`adapters/test_internals.py`、`ci/release.py` 的檔案清單。
- **工作**　依[內部圖契約](../architecture/architecture-explorer.md#內部圖契約)的六個步驟實作。
- **驗收**　案例 U、V、X。測試資料庫須由 CodeGraph 1.6.7 對合成 Spring 與 Vue 來源產生，或以相同結構建立。涵蓋類別路由前綴、介面實作、Vue 事件、遞迴、三項上限、無行號證據與不安全路徑。未授權測試須確認未開啟建置產物。

### BH-29 Go 端點與示範資料

- **範圍**　`internal/site/graph.go`、`internal/site/server.go` 及測試、`fixtures/go-demo/internals.json`、`ci/release.py` 的檔案清單。
- **工作**　新增 `GET /api/graph/internals`，核對轉接器回應的狀態、索引範圍與數量上限，不合格時回傳 `unavailable`。示範資料至少涵蓋 `orders` 與 `billing`，檔案與行號能銜接示範目錄的呼叫位置。
- **驗收**　三種狀態、參數錯誤、錯誤遮蔽，以及示範模式不需 Python 的測試。

BH-28 與 BH-29 都會改 `ci/release.py`，由後完成者合併。

### BH-30 內部展開

- **範圍**　`web/explore.*`、`web/graph-model.js`、`web/graph-view.js`。
- **工作**　展開與收合、受限與不可用說明、內外銜接、未定位的對外呼叫、對應的清單內容。
- **驗收**　案例 U、W、X 及使用情境 18 至 21。

### BH-31 第二批驗收

- **範圍**　`adapters/postgres_smoke.py`、`tests/web_smoke.py`、`adapters/README.md`、站點指南與驗收紀錄。
- **工作**　以一次性資料庫重播真實擷取器、內部圖與撤權。更新 `source_users` 的說明，註明它也允許查看內部方法名稱。
- **驗收**　網站、查詢及撤權、程式包三項通過。

## 第三批（選配）

### BH-32 Agent 查詢

- **範圍**　`internal/site/config.go`、`internal/site/mcp.go`、走訪函式與測試、站點範本與管道指南。
- **工作**　依[設計](../architecture/architecture-explorer.md#agent-查詢第三批選配)提供兩個唯讀工具。Go 走訪規則須與 `graph-model.js` 相同，以共用的合成案例核對。
- **驗收**　憑證隔離、綁定使用者撤權、上限與方向測試通過。既有案件 MCP 測試不變。

## 完成條件

1. 任務列出的案例有自動測試，並記錄實際命令與結果。未執行的驗收明確標示。
2. 規格、設計、指南與程式一致，任務表狀態已更新。
3. 公開檔案只含合成資料，測試產物位於 `~/workspace/`。
4. 每項任務至少一個獨立 commit，提交前依個人規範載入 `smart-commit`。推送與建立 PR 須由使用者要求。
