# 開發指南

[English](../en/guides/development.md) | 繁體中文

[開發規範](../../AGENTS.md) · [架構](../architecture/overview.md) · [規格](../requirements/spec.md) · [介面設計](../../DESIGN.md)

## 準備環境

需要的工具見[技術選型](../../.agent-rules/tech-stack.md)。建置與測試都在 `~/workspace/` 的隔離副本進行，產物不寫回來源目錄。

1. 建立副本，在副本根目錄設定私有快取並啟動示範模式。

   ```sh
   umask 077
   mkdir -p .local/tmp .local/cache .local/deps
   export TMPDIR="$PWD/.local/tmp" GOCACHE="$PWD/.local/cache" GOPATH="$PWD/.local/deps"
   export XDG_CACHE_HOME="$PWD/.local/cache" PLAYWRIGHT_BROWSERS_PATH="$PWD/.local/browsers"
   go run . -demo -data "$PWD/.local/reports"
   ```

2. 瀏覽器測試另裝 Playwright，瀏覽器會存到 `PLAYWRIGHT_BROWSERS_PATH`。

   ```sh
   python3 -m venv .local/venv
   .local/venv/bin/pip install playwright
   .local/venv/bin/playwright install chromium
   ```

3. 執行 `sh ci/check.sh`。修改前先確認全部通過。

網頁檔案編譯在執行檔內，修改 `web/` 後要重新執行 `go run` 或 `go build`。

## 找到要改的地方

| 想改 | 從這裡開始 |
|---|---|
| 判定結果或理由 | `internal/impact/decision.go`，規則見[判定優先序](../architecture/overview.md#判定優先序) |
| 走訪、停止條件與統計 | `internal/impact/analyze.go` |
| 版本選取與資料缺口 | `internal/site/catalog.go` |
| API 與授權 | `internal/site/server.go`、`internal/site/config.go` |
| 壓縮、快取與網頁資源 | `internal/site/transfer.go`、`internal/site/source.go` |
| AI 送件、重啟與查回 | `internal/site/jobs.go`、`internal/ai/` |
| 工作台 | `web/app.js`，各模組分工見[網頁模組](../architecture/overview.md#網頁模組) |
| 架構探索 | 先讀[注意事項](../tracking/handoff/architecture-explorer.md) |
| 從程式碼擷取關聯 | `adapters/` 與[服務索引](../examples/ci/README.zh-TW.md) |

一次改到多個元件時，核對[連動檔案與隱性約束](../../.agent-rules/project-structure.md)。

## 修改流程

1. 先寫會失敗的測試。改判定時，在 `internal/impact/rules_test.go` 或 `analyze_test.go` 補一個最小案例。
2. 修改程式，再依[驗收命令](../../.agent-rules/verification.md)按範圍重播。
3. 改動報告內容或判定時，用修改前的版本建立報告，再以新版重開。舊報告須仍可讀取且內容相同，若無法維持，先更新規格並說明影響。
4. 同步更新規格、設計或指南，依[追蹤規則](../../.agent-rules/tracking.md)留下紀錄。
5. 執行 `git diff --cached --name-status`，確認沒有私有資料。

## 撰寫文件

README 以英文為主，旁邊附 `README.zh-TW.md`。`docs/en/` 是中文文件的英文版，路徑與檔名相同。修改其中一份時同時更新另一份，標題、表格列與程式區塊的數量須一致。ADR、追蹤紀錄、`AGENTS.md` 與 `DESIGN.md` 只有中文。

每項事實只寫在一個地方，其他文件以連結指向它。各文件的責任見[文件索引](../README.zh-TW.md)。`python3 -B ci/check_docs.py` 會檢查連結、標題錨點、程式區塊語法和中英文件是否成對。程式區塊須標示 `sh`、`json`、`yaml`、`js`、`ts`、`mermaid` 或 `text`。
