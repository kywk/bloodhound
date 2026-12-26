# Bloodhound 實作計畫

重構範圍依[需求](../requirements/spec.md)、[架構](../architecture/overview.md)及[任務表](tasks.md)。本機僅以合成資料驗收，私有環境另外核對。

| 階段 | 交付與驗收 |
|---|---|
| 服務建置 | 前後端 CI 產生同版 CodeGraph 及 Raggle v3 知識。獨立驗證補充提案、發布、索引失敗及實際部署登記。 |
| 資料接入 | 依站點登入與部署時間解析版本，保留並存版本與缺口。以受限 PostgreSQL 角色核對圖形、來源節錄及撤權。 |
| 追查 | 從 SAP 或 HTTP 操作追到下游 API 與前端，逐跳保留欄位、版本、用途和來源。檢查未確認的映射、錯誤風險與多欄位組合。 |
| 網站及判讀 | 重播桌機與手機流程、三管道契約、MCP 讀權、失敗保留原報告和重啟續查。 |
| 專案發布 | 執行格式、競態與文件檢查。以程式包雜湊、部署切換和失敗回復測試檢查交付。 |
| 站點驗收 | 以部署端私有對照重播實際服務，分別核對漏報、誤報、待確認及查詢耗時。正式 Runner、模型與 Agent 由站點按核准設定接入。 |

## 架構探索

[跨服務圖、內部方法與選配 Agent 查詢](architecture-explorer.md)均已交付。站點依[驗收清單](../guides/acceptance.md)核對圖與清單一致、讀權及索引缺口。

## 既有驗收紀錄

[管線完整驗收](devlog/ci-delivery.md)涵蓋服務索引和專案部署。早期交付紀錄見 [CI/CD](devlog/ci-reference.md) 和 [Go 服務](devlog/go-rebuild.md)。
