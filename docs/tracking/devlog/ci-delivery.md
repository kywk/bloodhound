# CI/CD 交付驗收

2026-12-23 在 `~/workspace/tests/bloodhound/` 下建立獨立工作副本。使用 Go 1.27.4、Python 3.12.16、Node.js 22、CodeGraph、Dogstack v3（`d993fcd74ec1c999e6bd8c833fbe5564a9d77b72`）、PostgreSQL 16 與 pgvector。所有服務和 AI 回覆均使用合成資料。

| 測試 | 觀察結果 |
|---|---|
| [服務索引](../../../tests/ci_reference.py) | Nuxt、Spring 的快照與 CodeGraph 均可產生。竄改來源、替換資料庫、跨版本對照和越權 AI 提案會遭拒。單一索引器失敗時保留另一份產物。 |
| [整合重播](../../../tests/ci_postgres.py) | 同專案 MR 先無憑證驗證，再匯入預覽。拒絕跨專案 MR、非保護分支發布、MR 執行提案或登記部署。 |
| 正式發布與補算 | 兩個服務各使用自己的受限角色。未設定向量模型時已能取得文字版選擇紀錄。以 `embed` 單獨補算，再用新作業 ID 完整重建並發布。共 2 份快照、2 筆發布、13 筆向量。 |
| 部署事件 | 在正式發布前先登記部署。重送上下線事件後保留 2 個各 900 秒的區間與原發布標籤。相同事件改用另一 SHA 遭拒。 |
| [程式包與啟用](../../../tests/test_ci.py) | 模擬啟動確認，正常版可重複部署。新版檢查失敗後切回舊版，原版再次啟用。錯誤 SHA、被更動的程式包與無法核對的選擇紀錄均遭拒。 |

`sh ci/check.sh` 核對 27 份 Markdown、兩份 GitLab YAML、Java A–E、Go 競態、轉接器與部署腳本。`sh ci/integration.sh` 依序執行前後端發布與 Go 報告撤權重播。另在隔離目錄用 `release.py build`、`verify` 及 `deploy` 啟動實際 Go 程式包，首頁載入成功，合成目錄回傳 8 項生效操作，隨附的前後端 CI 入口可執行。測試以目前工作副本打包，使用當時的 HEAD 作為測試識別，並未建立正式發布版本。

完整命令與環境見[驗收指引](../../../.agent-rules/verification.md)。本機使用實際資料庫及擷取器，模型與主機啟動命令使用本機替身。未將程式部署到正式站點，未透過正式 GitLab Runner、實際 systemd 或外部模型驗收。

## 2026-12-26 單機預檢

隔離副本使用 Go 1.27.4、Python 3.13.15、Node.js 22.24.0。以 HEAD 作為測試識別，依[發布指南](../../../docs/guides/deployment.md#5-發布程式)重播 `python3 -B ci/release.py` 的 build、verify、preflight。指定不存在的發布目錄與執行即失敗的替身，預檢成功且目錄未建立。

`python3 -B -m unittest discover -s tests -p test_ci.py` 六項通過。合成測試確認未執行啟動檔、拒絕連結目錄與同 SHA 異內容，啟動失敗回復前版。原探測管線可能接受傳輸失敗的 200，修正後以 curl 替身確認拒絕。未執行真實部署、Runner、資料庫、systemd 或外部推論。
