# Bloodhound 任務

| 任務 | 交付狀態 | 驗收依據 |
|---|---|---|
| BH-15 重構邊界 | 三輪需求確認完成。Bloodhound 主動呼叫外部 A2A Agent，MCP 供按案取證。 | [詞彙表](../../GLOSSARY.md)、[架構決策](../adr/)、[規格](../requirements/spec.md) |
| BH-16 前後端 CI/CD | 已提供 Nuxt／Vue、Spring 入口，支援同版來源、AI 補充提案、發布及部署登記。 | [參考腳本](../examples/ci/README.md)、[重播紀錄](devlog/ci-reference.md) |
| BH-17 Go 服務與索引 | 已完成離線 SAP 契約、Raggle v3、版本與權限查詢、同版 CodeGraph 證據。 | [站點](../guides/site.md)、[轉接器](../../adapters/README.md)、[整合測試](../../adapters/postgres_smoke.py) |
| BH-18 逐跳與多欄位 | 已驗證轉傳、改名、衍生計算、嚴格解析、分支合流、組合用途和去重。 | [分析測試](../../internal/impact/analyze_test.go)、[版本測試](../../internal/site/scope_test.go) |
| BH-19 網站與 AI | 已完成 Go 內嵌網站、專案管理、三種判讀、MCP、重啟續查及舊版程式退役。 | [管道指南](../guides/providers.md)、[Go 驗收紀錄](devlog/go-rebuild.md) |
| BH-20 完整 CI/CD 與文件 | 服務 CI 補上隔離預覽、AI Gateway、同版重建選擇、獨立向量補算及部署退場。專案 CI 補上打包、手動部署、回復及文件檢查。 | [發布指南](../../ci/README.md)、[驗收紀錄](devlog/ci-delivery.md) |
| BH-21 工作台與效能 | 已完成操作、欄位及路徑分頁、風險與共同用途篩選、證據重驗、目錄與走訪優化。已重播合成案例及一次性資料庫。 | [效能與介面驗收](devlog/workbench-performance.md) |
| CH-16 事發版本索引 | 已交付選配的服務建置證據、版本摘要與正式建置選擇。 | [跨專案驗收](devlog/ch16.md) |
| BH-22 Raggle 更名 | 匯入、指令、變數與文件改用 Raggle。既有索引、資料庫角色及服務的舊 CI 變數仍可使用。 | [CI 測試](../../tests/test_ci.py)、[索引變數](../examples/ci/README.md) |
| BH-23 改用 Rudy | 三種判讀管道改由 Rudy 通訊，移除自製的 HTTP、A2A 與 Corgi 程式。連線測試不再推論，Corgi 成果須有有效回條，重啟後可查回遺失的 Corgi 送件。待獨立驗收與真實 Gateway 重播，Rudy 公開後才能由正式 Runner 建置。 | [管道指南](../guides/providers.md)、[升級步驟](../guides/site.md#升級至-rudy-版本)、[切換紀錄](devlog/rudy.md) |

## 站點導入

- 部署端維護者配置登入代理、資料集、私有 RFC 與 SDK 對照，驗證實際授權及測量大量快照的查詢時間。
- 各服務維護者在受信任的 Runner 核對索引、AI 提案、發布、部署事件和保留期限。
- AI 管理者用合成案件對核准的真實端點核對結果引用、拒絕、逾時與費用。部署端私有試點紀錄留在私有空間。

BH-01 至 BH-14 的 Python v2 服務及對應測試已退役。保留[獨立 Java 行為對照](../../fixtures/bh-01/README.md)與 [P3 歷史紀錄](devlog/p3-dogstack-postgresql.md)。
