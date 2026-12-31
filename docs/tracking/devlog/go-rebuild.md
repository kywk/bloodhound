# Go 服務與網站驗收

後續的服務索引與 Bloodhound 發布流程見[完整 CI/CD 驗收](ci-delivery.md)。

2026-12-23 在 `~/workspace/tests/bloodhound/` 下的獨立工作副本，以合成來源重播。使用 Go 1.27.4、Python 3.12、CodeGraph、Dogstack v3、PostgreSQL 16 加 pgvector，另以 Playwright 驅動 Chromium。未連線正式 SAP、模型、外部 Agent、Corgi 或 GitLab Runner。

| 規格案例 | 重播與觀察 |
|---|---|
| A、B、C | [分析器測試](../../../internal/impact/analyze_test.go)移除 `location`。摘要轉為 `region`，搜尋轉為 `filter`，投影有證據排除，動態讀取待確認。入口保留改名、整包兩條路徑。加入回呼後以迴圈待確認終止。 |
| D、I | 未知列舉值或型別遭嚴格解析拒絕，接受值有完整證據才排除。新增未知欄位時嚴格 DTO 有影響，寬鬆且未使用者已排除。移除行號或完整性聲明後改為待確認。 |
| E、L | [版本測試](../../../internal/site/scope_test.go)依時間切換 `v1`、`v2`，舊版轉傳、新版投影排除。並存版本保留兩條，缺少的 `archive` 版本有缺口。轉接器拒用不符的快照、來源與 CodeGraph。 |
| F、G、H | [站點測試](../../../internal/site/server_test.go)驗證重啟後已知任務只查件，未知受理狀態不重送。跨專案及跨使用者無法讀取。無效證據 ID、Agent 拒絕仍保留固定分析。 |
| J、K | [瀏覽器重播](../../../tests/web_smoke.py)在 1440×960 和 390×844 選取 SAP SD，測試未稅改含稅。結果為 2 個後端服務、2 支 API、2 個前端功能，共 4 條有影響、2 條待確認、1 條已排除。可開啟節錄、增加幣別變更、重開舊報告及切換候選版本。候選版不再標記再次乘稅率的風險。 |
| M | 相同案件分別送到本機模擬的直連模型、外部 A2A 及 Corgi，三種回覆均通過原案引用核對。外部 Agent 於處理中透過 MCP 取得 `e1`，錯誤授權及完成後的同一授權均遭拒。 |
| N | [CI 重播](ci-reference.md)涵蓋兩種框架、AI 提案、正式發布、向量與部署。新增同版來源雜湊及分別停用兩個索引器的測試。 |

另以[資料庫整合腳本](../../../adapters/postgres_smoke.py)執行真實 Spring 與 Nuxt 擷取。匯入三個服務，登記生效版本並用受限讀者查詢。Go API 從合成 RFC 對照找到 `demo-catalog` 的 `amount`、`demo-summary` 第 8 行的 `gross` 計算和 `demo-web` 第 7 行的顯示。原網址重開內容一致，撤銷受眾後回傳 404。此測試使用文字檢索。

## 重播方式

依[開發指南](../../guides/development.md#準備環境)設定私有建置路徑。以下命令分別需要 Go、Node.js、JDK 17 以上、Python、[CI 工具](../../examples/ci/README.zh-TW.md)或[一次性資料庫與轉接器](../../../adapters/README.zh-TW.md)。瀏覽器測試另在同一副本啟動 `-demo`，並以隔離的 Playwright 環境執行。

```sh
go mod verify
go vet ./...
go test -race -count=1 ./...
node --check web/app.js
sh fixtures/bh-01/verify.sh
python3 -B -m unittest discover -s adapters -v
python3 -B tests/ci_reference.py -v
go build -o .local/bloodhound .
BH_TEST_SERVER="$PWD/.local/bloodhound" python3 -B adapters/postgres_smoke.py -v
python3 -B tests/web_smoke.py 8765
```

固定案例的預期判定與受測輸出相符。Java A–E 是可獨立執行的行為對照，Go 另以人工標記的關聯測試規則。這些測試無法估算私有程式的漏報或誤報率。複雜資料流、SDK 動態呼叫、缺少解析設定或組合條件仍須由維護者核對。

## 規格核對

2026-12-26，BH-35。使用 Go 1.26.0，在隔離副本以 [README](../../../README.zh-TW.md#快速開始) 的示範資料啟動 `fc9725a`。將[站點範例](../../guides/api.md)送至 `POST /api/reports`，按[合成驗收基準](../../requirements/spec.md#合成驗收基準)替換欄位與版本。四案各得 7、17、7、5 條路徑，重開首案未受候選版本影響。

`GET /api/graph` 回傳 8 個節點與 7 條關係。原設計範例的節點順序與排序規則不符，且六處來源只列一處。已按實際回應修正節錄並核對內部圖入口。文件檢查使用 `python3 -B ci/check_docs.py`。本次核對既有服務，未從空白專案重建或連線正式站點。
