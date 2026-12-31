# 技術選型

版本以 [go.mod](../go.mod)、[服務索引工具清單](../docs/examples/ci/README.zh-TW.md)和[驗收紀錄](../docs/tracking/devlog/ci-delivery.md)為準。這裡只列選用限制。

| 範圍 | 限制 |
|---|---|
| 服務 | Go 1.26 以上，標準庫 HTTP，單程序，以私有 JSON 保存。合成模式不依賴外部系統。 |
| 網頁 | 內嵌的原生 HTML、CSS 與 ES 模組。沒有前端套件或建置步驟。 |
| AI 通訊 | 使用 [Rudy](../docs/adr/0007-rudy-for-ai-channels.md)，固定精確版本，不用 `replace`。MCP 使用官方 Go SDK。 |
| 知識庫 | Python 3.12 以上、Raggle v3 client、psycopg 3、PostgreSQL 與 pgvector。只讀同版 CodeGraph SQLite。 |
| 被分析服務 | Nuxt／Vue（JS、TS）與 Spring Java（OpenAPI 3 JSON）。SAP RFC 經離線契約和審核過的映射接入。 |
| 驗收工具 | POSIX shell、Go 競態檢查工具鏈、能直接載入 ES 模組的 Node.js（以 22.24.0 重播）、JDK 17 以上、Python、Ruby YAML。瀏覽器測試另需 Playwright 與 Chromium。 |
