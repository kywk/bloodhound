# Bloodhound

產品行為與驗收以[規格](docs/requirements/spec.md)為準。改介面先核對[架構與契約](docs/architecture/overview.md)，任務狀態見[任務表](docs/tracking/tasks.md)。

- 公開程式、文件、測試與 CI 只使用可重播的合成資料。真實服務、路由、SDK 對照、快照與試點結果留在部署端私有空間。
- 本機建置與測試在 `~/workspace/` 下的隔離副本執行，設定與產物放副本根目錄的 `.local/` 或 `local/`。禁止提交、強制加入或搬出後公開。提交前用 `git diff --cached --name-status` 核對。
- CI/CD 分為[本專案發布](ci/README.md)與[被分析服務的索引](docs/examples/ci/README.md)，入口與憑證分開。

按需查閱[技術選型](.agent-rules/tech-stack.md)、[目錄職責](.agent-rules/project-structure.md)、[工作追蹤](.agent-rules/tracking.md)與[驗收命令](.agent-rules/verification.md)。

介面修改前先讀 [DESIGN.md](DESIGN.md)，核對產品線版本、頂欄與架構探索的深色特例，依[驗收命令](.agent-rules/verification.md)重播。
