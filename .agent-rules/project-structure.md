# 修改入口

[執行元件](../docs/architecture/overview.md#執行中的元件)列出 Go 套件、網站與轉接器的責任。跨元件變更一起核對下列檔案。

| 變更 | 同步核對 |
|---|---|
| 逐跳判定與報告 | `internal/impact/`、`internal/site/server.go`、`web/report*.js`、`web/paths.js` 與 [API](../docs/guides/site.md#案件與管理-api) |
| 探索 | [圖形與走訪](../docs/tracking/handoff/architecture-explorer.md) |
| 示範資料或轉接器 | `fixtures/`、`adapters/`、`tests/` 及 [打包清單](../ci/release.py) |
| 交付 | [站點發布](../ci/README.md)或[被分析服務索引](../docs/examples/ci/README.md)各自的腳本、範例和管線 |
