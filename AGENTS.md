# Bloodhound

Go 單程序服務內嵌原生網頁。沿欄位逐跳找出受影響的下游，每次讀取都依當下讀權重驗。行為以[規格](docs/requirements/spec.md)為準，判定與授權以[架構契約](docs/architecture/overview.md)為準。

- **資料**　公開程式、文件、測試與 CI 只用可重播的合成資料。真實路由、SDK 對照、快照及試點結果留在部署端。`local/` 與 `.local/` 是私有產物，不讀取內容、不公開、不強制加入。提交前核對 `git diff --cached --name-status`。
- **環境**　在 `~/workspace/` 的隔離副本建置與測試，依[開發指南](docs/guides/development.md#準備環境)設定快取。
- **相容**　舊報告須能按原連結重開且內容相同。改動報告欄位、證據順序或判定前，先補行為測試。
- **驗收**　依[驗收命令](.agent-rules/verification.md)按異動範圍重播，再按[追蹤規則](.agent-rules/tracking.md)留下紀錄。

> **共用設計以 [DogStack](https://github.com/kywk/DogStack) 為準。** 任何介面、版型或樣式工作開始前，必須先讀 DogStack 的 [DESIGN.md](https://github.com/kywk/DogStack/blob/main/DESIGN.md)（本機位於 `~/workspace/DogStack`）。嚴格共用層與本檔衝突時，以 DogStack 為準。本專案的 `web/dogstack.css`、`web/theme.js`、`web/dogstack-i18n.js` 與 `ci/dogstack-i18n-check.mjs` 由 DogStack 同步，禁止直接修改；共用元件的異動先改 DogStack，再同步回來。主色由本專案的 `--color-brand-*` 覆寫。

語言與文件依 DogStack 的 [ARCHITECTURE.md](https://github.com/kywk/DogStack/blob/main/ARCHITECTURE.md)：

- 介面文字只放語言包（`web/locales/`、`site/locales/`）。後端句子須附[代碼](docs/guides/api.md#句子代碼)。
- `README.md` 用英文並附 `README.zh-TW.md`。`docs/en/` 與中文文件同步更新。
- 登入插畫與 README 的 HERO 使用同一張圖，左側固定淺底。

按異動範圍先讀：

| 範圍 | 文件 |
|---|---|
| 網頁外觀、文案或互動 | DogStack 的 DESIGN.md，再讀本專案 [DESIGN.md](DESIGN.md) |
| 架構探索、呼叫圖走訪 | [走訪與授權注意事項](docs/tracking/handoff/architecture-explorer.md) |
| 設定、API、MCP 或維運行為 | [文件索引](docs/README.zh-TW.md)，找到該事實唯一的文件後更新 |
| 跨元件修改 | [連動檔案與隱性約束](.agent-rules/project-structure.md) |
| 新增或升級依賴 | [技術選型](.agent-rules/tech-stack.md) |
| Bloodhound 自身發布 | [打包與管線](ci/README.zh-TW.md)、[部署設定指南](docs/guides/deployment.md) |
| 替其他服務建索引 | [服務索引](docs/examples/ci/README.zh-TW.md)，入口與憑證和專案發布分開 |
