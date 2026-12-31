# 成果驗收

[主規範](../AGENTS.md) · [規格](../docs/requirements/spec.md) · [工具需求](tech-stack.md)

在 `~/workspace/` 內的乾淨隔離副本，依[開發指南](../docs/guides/development.md#準備環境)設定私有快取與暫存路徑。先執行 `sh ci/check.sh`，再按異動範圍選擇以下驗收。

| 變更 | 重播 |
|---|---|
| 網站 | 啟動 `-demo`，執行 `python3 -B tests/web_smoke.py 8765`。導覽與驗證入口執行 `python3 -B tests/web_shell.py 8765`，可指定 `BH_SCREENSHOTS` 保存合成截圖。主題、記住選擇與深色對比執行 `python3 -B tests/web_theme.py 8765`。語言切換、英文逐頁殘留中文與文字截斷執行 `python3 -B tests/web_lang.py 8765`。各腳本彼此獨立，各用自己的服務與埠即可同時執行。大量資料與繪圖另跑 `python3 -B tests/web_scale.py 8765 --verify`。 |
| 版本與效能 | `go test ./internal/site -run TestVersions -bench BenchmarkVersions -benchmem`。比對條件見[目錄與報告量測](../docs/tracking/devlog/catalog-review.md#量測)。 |
| 資源、壓縮與來源快取 | `go test ./internal/site -run 'TestAssets|TestDataCompression|TestSourceReuse'`。大型來源量測加 `-bench BenchmarkLargeSource -benchmem`。 |
| 報告摘要文字 | `node tests/report_text.mjs`。 |
| 走訪與輪詢 | 操作查找與內部方法跑 `node tests/graph_model.mjs`。走訪比對 `go test ./internal/site -run 'TestTraceMatchesPage|TestWalkOverflowOrder|TestWalkNodeOverflow'`、`node tests/graph_walk.mjs`。輪詢比對 `node tests/report_result.mjs`。 |
| 前後端腳本 | 依[準備建置環境](../docs/examples/ci/README.zh-TW.md#準備建置環境)指定 `RAGGLE_CHECKOUT`，執行 `python3 -B tests/ci_reference.py -v`。 |
| 匯入與發布 | 在空白一次性資料庫設定 `BH_TEST_ADMIN_DSN`，執行 `python3 -B tests/ci_postgres.py -v`。 |
| 查詢及撤權 | 依[轉接器驗收](../adapters/README.zh-TW.md#合成測試)另備空白資料庫，執行 `go build -o .local/bloodhound .` 和 `BH_TEST_SERVER="$PWD/.local/bloodhound" python3 -B adapters/postgres_smoke.py -v`。 |
| 程式包 | 重播[打包與驗證](../ci/README.zh-TW.md#快速驗證)，用合成啟動命令驗證回復行為。 |
| 文件 | 執行 `python3 -B ci/check_docs.py` 及 `git diff --check`，另查核新增檔案。 |

可直接使用 [ci/integration.sh](../ci/README.zh-TW.md#重播整合測試) 串接上述兩項資料庫測試。資料庫須先完成 Raggle migrations，測試會建立角色與合成資料。兩個整合腳本皆禁止指向共用或正式資料庫。容器暫存資料只能 bind mount 至執行主機的專屬 `~/workspace/tests/bloodhound/<任務>/docker/postgres`，核對實際來源後才執行。結束時停止本次測試服務、清理可重建資料並保留[合成重播紀錄](../docs/tracking/devlog/ci-delivery.md)。
