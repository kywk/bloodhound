# Bloodhound 實作計畫

初期以 Dogstack DS-01 快照契約交接擷取器、查詢引擎及報告介面。P3 改由 PostgreSQL 上的 Dogstack Python client 讀取服務知識。

| 階段 | 實作順序 | 完成條件 |
|---|---|---|
| 第一里程碑：共同提供端 | 固定人工對照，建立最小擷取器與變更表單，跑通共同操作的兩條獨立消費路徑。 | 從網站可重播案例 A、B，能追到實際消費行為或看出待查原因。部署方以固定版本重播私有範例，留存差異清單。 |
| 遞迴與版本 | 延伸跨跳映射、分支合流與回呼，使用索引版本查詢；補上嚴格解析及快照缺口。 | 案例 C、D、E 的路徑與停止原因可重現，同一次調查固定各服務版本。 |
| AI 複核與交付 | 對候選組裝最小證據包，在既有腳本報告上附加解讀。重播全套案例。 | 每項解讀都能點回來源或明列證據不足；模型停用、來源不可讀時仍能產出可用報告。 |

後續語言與協定依未涵蓋的實際路徑增補擷取器。試點結果紀錄使用的快照、變更輸入、預期與實際路徑，以及造成差異的擷取或判讀步驟。分工見[任務表](tasks.md)，情境見[規格](../requirements/spec.md)。

## Gateway 背景判讀與站點試點

1. BH-08 先以合成租戶確認 Project、Workspace、Agent 與可見快照。由部署方確認手動送件與無人值守 CI 的身分來源。
2. BH-09 將現有逐路徑證據包接到背景任務，於報告保存原快照與提交紀錄，再依原使用者查詢。關閉 AI 可回復既有掃描與報告流程。
3. BH-10 重播 A–H，另外分項量測 Java 啟動與解析、Python 證據整理與多跳查詢的耗時及程序峰值記憶體。保留 Python 與現有 Java 擷取器，後續選型以目標主機量測與執行環境清單評估。

本機實作、A–H 合成重播與量測交接見[任務表](tasks.md#gateway-後續分工)。正式設定、身分核准、宿主與目標主機驗收由部署方及 PM 接續。[站點驗收](../guides/gateway.md#待站點驗收)

## 2026-12-01 本機整合驗收

Python 3.13 全套 35 項測試與修訂後的 A–H 驗收入口 `fixtures/bh-10/verify.py` 均通過。產品 HTTP client 對真實本機 Corgi 通過送件、重送、查詢與跨 Project 拒讀。正式 CI 身分與私有試點由站點簽認。

## 配合 Dogstack 重建（P3）

Dogstack 改為 PostgreSQL 上的統一實體＋關聯模型與五層存取控管，DS-01 快照契約與 `SnapshotIndex` 不保留、不遷移（`~/workspace/dogstack/docs/adr/0001-rebuild-on-postgresql-entity-relation-model.md`、`~/workspace/dogstack/docs/adr/0002-five-layer-access-control-with-audience.md`，詞彙見 `~/workspace/dogstack/GLOSSARY.md`）。Bloodhound 隨之改寫，不留破損狀態。

**依賴**：Dogstack P1（新 schema、Row-Level Security、MCP 與 CLI、Python client library、外部擷取器規範與合成 fixtures）完成後開工。

| 步驟 | 內容 | 結束條件 |
|---|---|---|
| 1 | Java 擷取器改輸出 Dogstack 新格式（**服務**、**操作**、schema／欄位、**關聯**、**證據**），定位為 Dogstack 外部擷取器規範的一個實作；由 CI 寫入身分寫入自己的**資料集**。 | A–H 合成服務以新擷取器產出的快照可被 Dogstack 驗證並匯入。 |
| 2 | 報告與分析改經 Dogstack client 查詢，不再直接讀快照 JSON 或 `scope.json`；讀者身分由 Corgi 工具授權 metadata 建立並宣告固定**用途**。 | 授權與版本選擇全由 Dogstack 判定；撤權後報告即無法讀取該證據。 |
| 3 | 欄位型別納入影響判斷：型別變更與新增列舉值依 Dogstack 欄位型別判定，取代擷取器推測。 | 新增型別變更合成案例，判定不依賴字串推測。 |
| 4 | 多跳走訪仍在 Bloodhound，但每跳查詢經 Dogstack；以本機 PostgreSQL＋合成資料集重播 A–H。 | 既有測試全綠，新整合測試通過。 |

分工見[任務表](tasks.md#配合-dogstack-重建p3)。
