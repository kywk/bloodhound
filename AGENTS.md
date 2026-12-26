# Bloodhound

先查[規格](docs/requirements/spec.md)與[架構契約](docs/architecture/overview.md)。改介面先讀 [DESIGN.md](DESIGN.md)，改探索另看[走訪與授權](docs/tracking/handoff/architecture-explorer.md)。

- 公開程式、文件、測試與 CI 只用可重播的合成資料。真實路由、SDK 對照、快照及試點結果留在部署端。
- 本機建置與測試依 [README](README.md#試跑合成案例)使用 `~/workspace/` 隔離副本，設定與產物限副本根目錄的 `.local/` 或 `local/`。禁止公開或強制加入，提交前核對 `git diff --cached --name-status`。
- 修改前補行為測試，保留舊報告重開、證據順序與每次讀取的授權檢查。依[驗收命令](.agent-rules/verification.md)重播，按[追蹤規則](.agent-rules/tracking.md)記錄結果。
- [專案發布](ci/README.md)與[服務索引](docs/examples/ci/README.md)分用入口和憑證。按需查[工具](.agent-rules/tech-stack.md)、[目錄](.agent-rules/project-structure.md)與[任務](docs/tracking/tasks.md)。
