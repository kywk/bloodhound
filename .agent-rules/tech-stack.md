# 技術選型

[主規範](../AGENTS.md) · [架構](../docs/architecture/overview.md) · [發布環境](../ci/README.md)

| 範圍 | 要求 |
|---|---|
| 服務 | Go 1.26 以上，套件依 [go.mod](../go.mod) 及 go.sum。標準庫 HTTP、內嵌原生 HTML、CSS 與 JavaScript，MCP 使用 Go SDK。判讀管道使用 [Rudy](../docs/adr/0007-rudy-for-ai-channels.md)，固定精確版本，不用 `replace`。 |
| 服務資料 | 單程序、站點私有 JSON 設定和報告。合成模式不依賴外部系統。 |
| 知識庫 | Python 3.12 以上、Raggle v3 client、psycopg 3、同版 migrations、PostgreSQL 與 pgvector。轉接器依授權讀取同版 CodeGraph SQLite。 |
| 被分析服務 | Nuxt／Vue（JS、TS）和 Spring Java（OpenAPI 3 JSON）。SAP RFC 透過離線契約和審核過的映射接入。 |
| 索引建置 | Git、CodeGraph CLI、Raggle 原始碼與擷取器、Node.js 20 以上及 Nuxt 依賴。工具版本需固定。 |
| 驗收 | `ci/check.sh` 需要 POSIX shell、Go 競態檢查工具鏈、能直接載入 ES 模組的 Node.js（本機以 22.24.0 重播）、JDK 17 以上、Python 及 Ruby YAML。瀏覽器測試另需 Playwright 和 Chromium。 |

正式部署採與目標主機相符的平台程式包。實測版本見[驗收紀錄](../docs/tracking/devlog/ci-delivery.md)。
