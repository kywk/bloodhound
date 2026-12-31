# BH-23 判讀管道改用 Rudy

2026-12-24，以 `986dcd9` 為基準，在 macOS arm64 的隔離工作樹驗證。使用 Go 1.26.12、Python 3.12.16、OpenJDK 27.0.1、Rudy `v0.0.0-20261224060041-50e04434f154`。只用合成資料，未連線真實模型、Agent 或 Corgi Gateway。

## 變更

- 移除 `internal/ai` 自製的 HTTP、A2A、Corgi 探索與簽章程式。保留 `ai.Validate`、`ai.Test`、`ai.Run`，新增只查回、不送件的 `ai.Recover`。
- 站點仍負責端點核准、送件前與採用前的讀權重驗、引用核對、MCP 取證及報告持久化。設定與報告格式不變。
- 連線測試不再推論。模型讀清單，外部 Agent 讀名片，Corgi 核對別名、名片簽章與契約。
- 重啟時沒有任務 ID 的 Corgi 案件依原訊息識別碼查回。關閉服務時，這類案件保留 `running`，留待下次啟動。

## 行為差異

| 情況 | 原行為 | 現行為 |
|---|---|---|
| Corgi `project` 填 slug | 自動換成正式 ID | 送件前拒絕，連線測試提示核對 |
| Corgi 回條遺失、無效，或暫時取不到驗證公鑰 | 未檢查 | `invalid`，不採用成果，不自動重查 |
| Corgi 沒有輸入契約 | 送件前拒絕 | 可送件，連線測試回報失敗 |
| Corgi 契約不符 | 只檢查頂層欄位與型別 | 以完整 JSON Schema 驗證 |
| 送件後收到重新導向 | `failed` | `uncertain` |
| 模型回覆缺少 `finish_reason` | 接受 | `uncertain` |
| 外部 Agent 在 JSON 外另附文字 | 拒絕 | 只採用唯一的 JSON |
| 唯讀查詢暫時失敗 | 立即放棄 | 最多額外重試兩次 |
| 主機名稱含底線，或位於測試網段等特殊位址 | 部分接受 | 拒絕 |

推論與送件在所有情況都只送一次。

## 驗證

- [管道測試](../../../internal/ai/ai_test.go)以 `rudytest` 模擬三種來源，核對請求次數、JSON 物件模式、名片與回條、契約、2 MiB 上限、回應遺失與憑證不外洩。
- [站點測試](../../../internal/site/server_test.go)從報告與設定 API 送件，核對狀態、重啟查回及關閉服務時的保留行為。
- [獨立驗收案例](../../../tests/rudy/README.zh-TW.md)從站點入口核對三管道等效、撤權、重啟接續、故障與不重送。合流後對正式程式植入 15 項缺陷，全部由案例抓到。
- 驗收發現兩種舊設定會使設定頁回 500，已修正：網址主機尾端帶點、模型名稱前後有空白。
- `sh ci/check.sh` 的結果為模組驗證、格式、vet、Go race、JavaScript 語法、Java A–E、Python 測試及文件檢查均通過。[升級盤點命令](../../guides/operations.md#升級至-rudy-版本)以一筆合成紀錄試跑。

重播時依[開發指南](../../guides/development.md#準備環境)設定隔離快取，再執行 `sh ci/check.sh`。Rudy 已公開，以全新快取從公開 Go 代理下載上述版本，校驗值與 `go.sum` 一致，完整檢查通過。

## 尚未驗證

真實 Corgi Gateway、實際模型與 Agent、舊版程式留下的真實在途工作、正式 Runner 建置及程式包部署。瀏覽器畫面未重播，本次只修改 Corgi Project 欄位的標籤與提示。

## 升級至 v0.2.0

2026-12-25，以 `bba6f3a` 為基準，在 macOS arm64 的隔離工作樹驗證。使用 Go 1.26.0、Python 3.13.15、Node.js 22.24.0、OpenJDK 21.0.9。只用合成資料。

Rudy 由候選版 `v0.0.0-20261224060041-50e04434f154` 改為正式版 `v0.2.0`（提交 `0844f25b26c7e4f1ac2b9c07b9cd0d97b14a5fa5`）。從公開 Go 代理下載，`go.sum` 的校驗值為 `h1:unPPEhw4sI5KSGrJaW4gW3CQ7rRcGreU7DDFmMISYRU=`，與提供者公布的相同。其他相依版本不變。

| [v0.2.0 變更](https://github.com/kywk/rudy/blob/v0.2.0/CHANGELOG.md) | 對 Bloodhound 的影響 |
|---|---|
| 未設定 `MaxResponseBytes` 時，一般回應上限 32 MiB、事件串流 256 MiB | 無。三管道已明確設為 2 MiB。 |
| 移除 `RunOptions.RemoteDeadline` 與 `corgi.Reason*` | 無，未使用。 |
| `Runtime.Transport` 改為 `*http.Transport` | 無，未設定。 |
| 外部 Agent 回報完成但未附成果時，`Run` 查件一次，不重送 | 取代 `internal/ai` 的相同處理，見[收尾](#收尾)。 |

產品程式與測試案例未修改。`tests/rudy/check.sh` 的版號檢查改為同時接受候選版與 `v0.1.0` 以上的 `v0.x` 正式版。`bash tests/rudy/check.sh` 與 `sh ci/check.sh` 均通過，包含架構探索的站點測試。上述尚未驗證的項目仍待處理。

## 收尾

2026-12-26 移除已由 Rudy v0.2.0 取代的程式與檢查。

- `internal/ai` 原有的補查分支與 Rudy 重複，Agent 始終沒有成果時會多查一次。移除後由 [TestAgentWithoutCard](../../../internal/ai/ai_test.go) 核對只送件一次、補查一次，且沒有成果時不採用。
- `tests/rudy/check.sh` 只接受正式版號，不再列出已淘汰的候選版與已刪除的檔案。
