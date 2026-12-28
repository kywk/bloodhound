# 架構探索維護注意事項

[規格](../../requirements/architecture-explorer.md) · [介面與走訪設計](../../architecture/architecture-explorer.md) · [驗收命令](../../../.agent-rules/verification.md) · [合成重播](../devlog/architecture-explorer.md)

修改走訪規則時，同步更新 `internal/site/walk.go` 與 `web/graph-model.js`。以 `TestTraceMatchesPage` 比對方向、順序與上限，確認環境有 Node.js，避免測試略過。

- **關聯**　依[關係判定](../../architecture/architecture-explorer.md#關係判定)處理方向、並存版本和同位置去重。不可改動既有報告的序列化結果，否則重開時證據比對會失敗。
- **內部入口**　依[內部圖契約](../../architecture/architecture-explorer.md#內部圖契約)核對讀權與位置。Spring route 可能缺類別前綴，OpenAPI 可能沒有行號，Nuxt 的 `call-scan` 指向呼叫端。升級 CodeGraph 時重驗這三種來源。
- **網頁**　無狀態的顯示元件放在 `web/explore-parts.js`，`web/explore.js` 只留載入、狀態與事件。CSP、模組位置與打包清單見[連動檔案](../../../.agent-rules/project-structure.md)。
