# Bloodhound

從一個 HTTP API 或 SAP RFC 函式出發，追查欄位異動會傳到哪些服務、API 和前端功能。網站把每條路徑列為有影響、已排除或待確認，並保留版本、來源和判定理由。可選用 AI 比對新舊業務規則，AI 的解讀和引用另行呈現。

| 目標 | 入口 |
|---|---|
| 試跑欄位異動 | [合成案例](#試跑合成案例) |
| 替前後端服務建索引 | [CI/CD 操作指南](docs/examples/ci/README.md)、[GitLab 範本](docs/examples/ci/gitlab-ci.yml) |
| 驗證和部署 Bloodhound | [發布指南](ci/README.md)、[根目錄管線](.gitlab-ci.yml) |
| 接入真實資料 | [站點與 SAP](docs/guides/site.md)、[Raggle 與 CodeGraph](adapters/README.md) |
| 核對結果 | [測試命令](.agent-rules/verification.md)、[CI/CD 驗收](docs/tracking/devlog/ci-delivery.md) |

## 試跑合成案例

使用 Go 1.26 以上。請在實體路徑位於 `~/workspace/` 的隔離工作副本執行，將編譯與測試產物放在該副本的 `.local/`。首次執行需要能取得 `go.mod` 中的相依套件。

```sh
umask 077
mkdir -p .local/tmp .local/cache .local/deps
export TMPDIR="$PWD/.local/tmp" GOCACHE="$PWD/.local/cache" GOPATH="$PWD/.local/deps"
go run . -demo -data "$PWD/.local/reports"
```

開啟 [本機工作台](http://127.0.0.1:8765)，按「開始分析」。也可以從「試跑合成案例」套用預填內容，再調整欄位。示範模式只使用[合成契約及欄位證據](fixtures/go-demo/catalog.json)，不需要 Python、SAP、資料庫或 AI。此模式略過登入並停用對外判讀，限本機體驗，資料目錄須與正式站點分開。

- **金額規則**　預選 SD 模組的 `Z_DEMO_ORDER`，將 `ORDER.AMOUNT` 從未稅改為含稅。展開發票路徑，核對消費端再次乘稅率因子的風險和結帳畫面的顯示位置。
- **多欄位**　新增 `ORDER.CURRENCY`，填入新舊幣別。檢查同一功能同時使用金額與幣別的路徑，並核對去重後的功能數。
- **DTO 相容性**　切換至 `orders` 的 `GET /orders/{id}`，在輸出新增 `discountReason`。對照拒絕未知欄位、容許未知欄位且未使用、動態鍵取值三種判定。
- **候選版**　在「時間與版本」輸入服務 `billing`、版本 `2.0.0`，或直接填入 `{"billing":["2.0.0"]}`。以同一金額變更重跑，確認候選版只轉傳，原報告仍保留 1.4.0 的證據。

### 探索呼叫關係

按上方「架構探索」，或直接開啟 [本機探索頁](http://127.0.0.1:8765/explore.html)。

- 按 `Ctrl K`（macOS 為 `⌘ K`）搜尋 `orders`，選取 `GET /orders/{id}` 作為起點。五個呼叫端在左，SAP RFC 在右，加上第二層的結帳功能共 8 個節點、7 條關係。
- 拖曳可旋轉，點選節點查看來源檔案與行號，雙擊改為起點。右側工具可暫停流向動態。
- 選取起點 `GET /orders/{id}` 後按「展開內部方法」，可看到控制器經介面、重試到 `OrderClient::fetch`，再接到 SAP RFC。示範只收錄訂單、帳單與訂單明細。
- 切換為清單可複製文字到會議紀錄。寬度 900 px 以下只提供清單，600 px 以下逐筆列出呼叫端、被呼叫端、依據與來源。
- 工作台與探索頁搜尋沒有結果時，按「清除篩選」回到搜尋框。保留時間、版本與探索頁的排序。
- 選取 API 後按「建立變更案」，帶著相同版本回到工作台分析欄位影響。

沒有線不代表沒有呼叫。動態呼叫與未索引的服務可能缺漏。

### 核對分析報告

- 先看服務、API 和前端功能的去重數量。按「有風險」查找須優先驗證的行為，按「多欄位」比對不同來源的共同用途。兩者都是原判定的篩選條件，數量不能加到三種判定的總和。
- 在影響路徑輸入服務、操作、欄位或版本即可跨頁搜尋。每頁最多 20 條，展開後點檔名可核對來源。開啟證據時會重新檢查讀權。
- 編輯變更案後，畫面上的「先前報告」仍屬於原案。重新分析會建立新連結，原連結可重開固定版本。

效能比較與重播方式見[工作台驗收紀錄](docs/tracking/devlog/workbench-performance.md)。

## 串接服務

1. 依 [CI/CD 範例](docs/examples/ci/README.md)在 Nuxt／Vue 或 Spring 服務產生 CodeGraph、Raggle v3 快照和版本清單。MR 可先驗證或匯入預覽，受保護主線發布正式知識。服務 CI 可獨立向 LLM Gateway 取得待審查提案。CD 另登記實際上線與退場事件。
2. 依[資料轉接器指南](adapters/README.md)配置 Python 3.12、Raggle client、PostgreSQL 讀者及私有索引位置。依[站點指南](docs/guides/site.md)掛載 SAP 離線契約與欄位對照，接入登入代理。
3. 管理者可啟用[直連 LLM、外部 A2A Agent 或 Corgi](docs/guides/providers.md)。Bloodhound 主動呼叫外部 Agent。MCP 提供執行中案件的證據查詢，另可選擇[開放 Agent 查詢呼叫關係](docs/guides/site.md#agent-查詢呼叫關係)。
4. 部署後依[站點驗收清單](docs/guides/acceptance.md)核對登入、授權、資料與判讀，再開放使用。

詳見[架構](docs/architecture/overview.md)、[規格](docs/requirements/spec.md)、[詞彙](GLOSSARY.md)及[驗收紀錄](docs/tracking/devlog/go-rebuild.md)。

## 授權

Copyright 2026 yu-zhi.chen。以 [Apache License 2.0](LICENSE) 授權，散布時請保留 [NOTICE](NOTICE)。
