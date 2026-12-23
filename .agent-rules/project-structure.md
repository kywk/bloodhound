# 目錄職責

[主規範](../AGENTS.md) · [架構](../docs/architecture/overview.md)

| 路徑 | 職責 |
|---|---|
| `main.go`、`web/` | 服務啟動與內嵌網站。 |
| `internal/site/` | HTTP、MCP、身分、資料來源、報告與背景工作。 |
| `internal/impact/` | 欄位規則、逐跳走訪及統計。 |
| `internal/ai/` | 案件判讀的三種管道。 |
| [adapters/](../adapters/README.md) | Dogstack 與同版證據查詢，含整合重播。 |
| [.gitlab-ci.yml](../.gitlab-ci.yml)、[ci/](../ci/README.md) | Bloodhound 自身的驗證、打包及部署。 |
| [docs/examples/ci/](../docs/examples/ci/README.md) | 被分析服務的索引、AI 提案與部署登記。 |
| `fixtures/`、`tests/` | 公開合成來源、規則對照和跨元件測試。 |
| `docs/requirements/`、`docs/architecture/`、`docs/adr/` | 規格、元件責任與決策。 |
| `docs/guides/`、`docs/examples/` | 站點接入、AI 管道、設定及部署範本。 |
| `docs/tracking/` | 實作計畫、任務與驗收紀錄。 |

隔離工作副本中的 `.local/` 存放建置、測試及部署產物。私有資料依主規範隔離。
