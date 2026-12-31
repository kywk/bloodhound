# BH-34 逐跳判定與報告更新

2026-12-26 以 `34a7a47` 為基準，在 Apple M5 Pro 隔離副本使用 Go 1.26.0、Node.js 22.24.0、Playwright 1.66.1 與 Chromium 161.0.8219.4。接續 [BH-33 結構審查](dense-walk.md) 的兩項 P2。

## 分析引擎

[follow](../../../internal/impact/analyze.go) 保留單跳的處理順序。將巢狀改名、消費端紀錄、共同用途分組、傳遞方向和[判定](../../../internal/impact/decision.go)分開。若缺少證據或上游不確定，本跳與後續傳遞均維持待確認。

- 先在原版跑過新增的[合流案例](../../../internal/impact/analyze_test.go)，再重構。兩個巢狀欄位改名後作為請求送出，最終共同驗證。核對共用證據編號、個別風險與合流順序。
- 用原版建立 148 案，新版逐案重開，再以相同輸入重建。涵蓋示範目錄的目前版本與 billing 雙版本、下架、新增、移除、型別、列舉、語意與多欄位變更。重開內容一致，重建後僅編號和建立時間不同。
- 5,000 操作的 BenchmarkAnalyze 前後每次均為 32,978 次配置、約 3.22 MB。這次拆分以維持行為為目標。

## 輪詢

[輪詢排程](../../../web/report.js) 與畫面更新分開處理。[結果比對](../../../web/report-result.js) 先比統計、缺口及證據，再比路徑，遇差異即停止。只有 AI 變動時保留搜尋、分頁與展開狀態。模擬 304、更新 AI、移除證據的連續回應，確認沿用正確的 ETag 並移除舊證據連結。

| 合成量測 | 原本序列化比較 | 直接比較 |
|---|---:|---:|
| Chromium | 0.90 ms | 0.70 ms |
| Node.js | 2.19 ms | 0.88 ms |

兩組資料各有 1,000 條八跳路徑，使用不同合成欄位內容。排除前四次，取後續 31 次中位數。只測解析後的比較，不含網路、伺服器與畫面繪製。304 仍直接略過比較。

伺服器保留[每次讀取重新核對證據](../../architecture/overview.md#保存與授權)的機制。七條路徑的示範報告重驗中位數為 0.101 ms，含載入本機目錄與重算，不含外部轉接器。未以跨請求快取取代授權核對。

## 重播

依[開發指南](../../guides/development.md#準備環境)設定隔離副本，瀏覽器測試另啟動本機示範服務。四種寬度重播與大量資料檢查通過。未驗證正式站點、外部資料庫或實際 AI 服務。

```sh
sh ci/check.sh
go test ./internal/impact -bench BenchmarkAnalyze -benchmem -count 3
go test ./internal/site -run TestConditionalReportAlwaysRechecksEvidence -bench BenchmarkCheckEvidence -benchmem -count 3
node tests/report_result.mjs
python3 -B tests/web_smoke.py 18765
python3 -B tests/web_scale.py 18765 --verify
```
