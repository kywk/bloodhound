# Bloodhound 任務

| 任務 | 交付狀態 | 驗收依據 |
|---|---|---|
| BH-15 重構邊界 | 三輪需求確認完成。Bloodhound 主動呼叫外部 A2A Agent，MCP 供按案取證。 | [詞彙表](../../GLOSSARY.md)、[架構決策](../adr/)、[規格](../requirements/spec.md) |
| BH-16 前後端 CI/CD | 已提供 Nuxt／Vue、Spring 入口，支援同版來源、AI 補充提案、發布及部署登記。 | [參考腳本](../examples/ci/README.md)、[重播紀錄](devlog/ci-reference.md) |
| BH-17 Go 服務與索引 | 已完成離線 SAP 契約、Raggle v3、版本與權限查詢、同版 CodeGraph 證據。 | [站點](../guides/site.md)、[轉接器](../../adapters/README.md)、[整合測試](../../adapters/postgres_smoke.py) |
| BH-18 逐跳與多欄位 | 已驗證轉傳、改名、衍生計算、嚴格解析、分支合流、組合用途和去重。 | [分析測試](../../internal/impact/analyze_test.go)、[版本測試](../../internal/site/scope_test.go) |
| BH-19 網站與 AI | 已完成 Go 內嵌網站、專案管理、三種判讀、MCP、重啟續查及舊版程式退役。 | [管道指南](../guides/providers.md)、[Go 驗收紀錄](devlog/go-rebuild.md) |
| BH-20 完整 CI/CD 與文件 | 服務 CI 補上隔離預覽、AI Gateway、同版重建選擇、獨立向量補算及部署退場。專案 CI 補上打包、手動部署、回復及文件檢查。[唯讀預檢](devlog/ci-delivery.md#2026-12-26-單機預檢)已通過本機合成測試，待主機驗收。 | [發布指南](../../ci/README.md)、[驗收紀錄](devlog/ci-delivery.md) |
| BH-21 工作台與效能 | 已完成操作、欄位及路徑分頁、風險與共同用途篩選、證據重驗、目錄與走訪優化。已重播合成案例及一次性資料庫。 | [效能與介面驗收](devlog/workbench-performance.md) |
| CH-16 事發版本索引 | 已交付選配的服務建置證據、版本摘要與正式建置選擇。 | [跨專案驗收](devlog/ch16.md) |
| BH-22 Raggle 更名 | 匯入、指令、變數與文件改用 Raggle，舊 CI 變數已停用。既有索引與資料庫角色沿用。 | [CI 測試](../../tests/test_ci.py)、[索引變數](../examples/ci/README.md) |
| BH-23 改用 Rudy | 三種判讀管道改由 Rudy 通訊，移除自製的 HTTP、A2A 與 Corgi 程式。連線測試不再推論，Corgi 成果須有有效回條，重啟後可查回遺失的 Corgi 送件。獨立驗收已通過，待真實 Gateway 重播與正式 Runner 建置。 | [管道指南](../guides/providers.md)、[升級步驟](../guides/site.md#升級至-rudy-版本)、[切換紀錄](devlog/rudy.md) |
| BH-34 逐跳判定與報告更新 | 已拆分單跳處理與輪詢更新，驗證舊報告重開及證據異動。 | [重構驗收](devlog/report-refactor.md) |
| BH-35 規格與文件核對 | 已比對四組示範報告、呼叫方向與站點契約。 | [重播紀錄](devlog/go-rebuild.md#規格核對) |
| BH-36 目錄與報告操作 | 已重播版本去重、操作查找、內部方法、報告摘要篩選與舊報告重開。正式站點效能待量測。 | [審查與量測](devlog/catalog-review.md) |
| BH-37 全面檢視 | 已完成來源快取、壓縮與資源快取、報告摘要與續編、快速鍵、模組拆分與文件精簡。代理轉送 `/v/` 與正式站點效能待部署端核對。 | [量測與重構紀錄](devlog/overhaul.md) |
| 介面 1.0.0 | 工作台、架構探索與站點驗證提示已完成合成驗收，低高度圖例、視角操作與選單焦點均通過瀏覽器重播，代理登入待部署端核對。 | [設計](../../DESIGN.md)、[重播紀錄](devlog/ui-alignment.md) |

## 架構探索

修改前先讀[注意事項](handoff/architecture-explorer.md)。

| 任務 | 狀態 | 驗收依據 |
|---|---|---|
| BH-24 圖資料 API | 已完成 `GET /api/graph`、關聯標記與去重轉移。變更前後的 184 件合成案內容相同。 | [範圍與驗收](architecture-explorer.md#bh-24-圖資料-api) |
| BH-25 API 列表與清單檢視 | 已完成搜尋、篩選、排序、明細、清單、分享連結及帶入變更案。 | [範圍與驗收](architecture-explorer.md#bh-25-api-列表與清單檢視) |
| BH-26 3D 呼叫圖 | 已完成桌面版互動圖，窄螢幕只保留清單。300 個節點、1,000 條關係的實測低於效能目標。 | [範圍與驗收](architecture-explorer.md#bh-26-3d-呼叫圖) |
| BH-27 第一批驗收 | 已通過本機合成驗收，使用者已確認並合併。 | [驗收紀錄](devlog/architecture-explorer.md) |
| BH-28 轉接器內部圖 | 已完成，介面、頁面事件、遞迴、上限與未授權不開檔皆有測試。 | [範圍與驗收](architecture-explorer.md#bh-28-轉接器內部圖) |
| BH-29 Go 端點與示範資料 | 已完成，三種狀態、參數錯誤與錯誤遮蔽皆有測試。 | [範圍與驗收](architecture-explorer.md#bh-29-go-端點與示範資料) |
| BH-30 內部展開 | 已完成展開與收合、內外銜接、未定位呼叫，以及受限和不可用說明。四種寬度重播通過。 | [範圍與驗收](architecture-explorer.md#bh-30-內部展開) |
| BH-31 第二批驗收 | 已通過網站、查詢及撤權、程式包三項合成驗收。 | [驗收紀錄](devlog/architecture-explorer.md#第二批) |
| BH-32 Agent 查詢 | 已完成兩個唯讀工具、獨立憑證與綁定讀者。走訪結果與頁面逐案相同。 | [驗收紀錄](devlog/architecture-explorer.md#第三批) |
| BH-33 密集圖與行動版清單 | 已完成走訪上限優化、目錄篩選復原和窄螢幕清單。待站點量測。 | [效能與結構審查](devlog/dense-walk.md) |

## 站點導入

部署後依[站點驗收清單](../guides/acceptance.md)逐項核對。

- 部署端維護者配置登入代理、資料集、私有 RFC 與 SDK 對照，驗證實際授權及測量大量快照的查詢時間。
- 各服務維護者在受信任的 Runner 核對索引、AI 提案、發布、部署事件和保留期限。
- AI 管理者用合成案件對核准的真實端點核對結果引用、拒絕、逾時與費用。部署端私有試點紀錄留在私有空間。

BH-01 至 BH-14 的 Python v2 服務及對應測試已退役。保留[獨立 Java 行為對照](../../fixtures/bh-01/README.md)與 [P3 歷史紀錄](devlog/p3-dogstack-postgresql.md)。
