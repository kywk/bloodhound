# 設定參考

[English](../en/guides/configuration.md) | 繁體中文

[部署步驟](deployment.md) · [契約格式](contracts.md) · [判讀管道](providers.md) · [轉接器設定](../../adapters/README.zh-TW.md#站點設定)

## 啟動參數

| 參數 | 說明 |
|---|---|
| `-data` | 必填。報告與後台設定的私有目錄，不存在時以 0700 建立。每個程序使用自己的目錄。 |
| `-site` | 站點設定檔。與 `-demo` 擇一。 |
| `-demo` | 使用合成資料，略過登入並停用對外判讀。須在含 `fixtures/` 的目錄執行，僅供本機使用。 |
| `-listen` | 預設 `127.0.0.1:8765`。只接受迴路 IP。 |

## 站點設定檔

完整範例見 [site.example.json](../examples/site.example.json)，最小範例見[部署步驟](deployment.md#3-填寫設定與密鑰)。密鑰只填環境變數名稱，不寫入設定檔。

| 欄位 | 必填 | 說明 |
|---|---|---|
| `proxyKeyEnv` | 是 | 代理密鑰的環境變數名稱。變數為空時無法啟動。 |
| `projects[]` | 是 | 至少一個專案。 |

每個專案的欄位：

| 欄位 | 必填 | 說明 |
|---|---|---|
| `id` | 是 | 1 至 64 個英數字、`_` 或 `-`，以英數字開頭，不可重複。 |
| `readers` | 是 | 使用者識別碼對應角色。`reader` 可建案並讀取自己的報告。`admin` 另可設定與測試 AI，但不能讀取他人的報告。 |
| `environments` | 是 | 部署環境名稱，第一項為預設。 |
| `sources` | 擇一 | [契約檔](contracts.md)路徑陣列。全專案讀者都能看到內容，節錄可能送往已啟用的 AI。 |
| `adapter` | 擇一 | [轉接器](../../adapters/README.zh-TW.md#站點設定)的固定命令與參數陣列。可與 `sources` 並用。 |
| `destinations` | 否 | 允許的 AI 目的地。後台只能使用這裡列出的組合。 |
| `settings` | 否 | 初始的 `defaultMode` 與 `providers`，格式見[判讀管道](providers.md#基底網址與金鑰)。後台儲存過後改用後台的設定。 |
| `mcpKeyEnv` | 否 | [外部 Agent 取證](agents.md#外部-agent-補查證據)的密鑰變數，不可與 `proxyKeyEnv` 相同。 |
| `explorer` | 否 | [Agent 查詢](agents.md#agent-查詢呼叫關係)的 `keyEnv` 與綁定讀者 `user`。密鑰變數不可與任何其他用途共用。 |

`destinations[]` 的欄位：

| 欄位 | 說明 |
|---|---|
| `mode` | `llm`、`a2a` 或 `corgi`。 |
| `url` | 完整基底網址，須與後台填寫的相同，結尾斜線可省略。 |
| `keyEnv` | 出站密鑰的環境變數名稱。不需認證的模型或外部 Agent 可省略。 |
| `project`、`alias` | 僅 Corgi 使用。`project` 填正式 ID，不可用 slug。 |
| `private` | 核准內網 HTTPS 位址時設為 `true`。可用範圍見[管道指南](providers.md#基底網址與金鑰)。 |

## 站點身分標頭

代理驗證使用者後，對每個請求設定以下標頭，並覆寫外部傳入的同名標頭。

| 標頭 | 值 |
|---|---|
| `Authorization` | `Bearer` 加一個空格及代理密鑰 |
| `X-Bloodhound-Project` | `projects[].id`，例如 `demo` |
| `X-Bloodhound-User` | `readers` 中的使用者識別碼，例如 `analyst` |

## 環境變數

服務讀取設定檔指名的變數，轉接器沿用服務的完整環境。

| 變數（範例名稱） | 用途 |
|---|---|
| `BH_PROXY_TOKEN` | `proxyKeyEnv` |
| `BH_MCP_TOKEN` | `mcpKeyEnv` |
| `BH_EXPLORER_TOKEN` | `explorer.keyEnv` |
| `BH_MODEL_KEY`、`BH_AGENT_KEY`、`BH_WORKSPACE_KEY` | `destinations[].keyEnv` |
| `DEMO_READER_DSN` | 轉接器 `dsn_env` 指名的資料庫連線 |
| `RAGGLE_EMBED_*` | 轉接器使用混合搜尋時的向量設定 |

部署用的 `BH_RELEASE_ROOT`、`BH_ACTIVATE` 和 `BH_PROBE_CONFIG` 只供[發布程式](deployment.md#5-發布程式)使用。被分析服務的 CI 變數另見[服務索引](../examples/ci/README.zh-TW.md#gitlab-ci-與部署登記)。

## 何時生效

| 變更 | 生效時機 |
|---|---|
| `site.json` | 下一次請求。格式錯誤時全站回傳 401，請先以相同檔案試啟動再替換。 |
| 契約檔 | 下一次請求。 |
| 轉接器設定 | 下一次查詢。 |
| 後台 AI 設定 | 儲存後立即生效。使用舊設定的未完成案件會標為 `restricted`。 |
| 環境變數與密鑰 | 重新啟動服務。 |

後台設定存於 `<資料目錄>/<專案>/settings.json`，優先於 `site.json` 的 `settings`。每次使用仍會核對 `destinations`。

## 固定上限

以下數值寫在程式中，無法設定。

| 項目 | 上限 |
|---|---|
| 請求本文 | 512 KiB |
| 每案變更 | 64 筆 |
| 每案路徑與關聯檢查 | 1,000 條、100,000 筆。超過時停止並列為缺口 |
| 每條路徑 | 16 跳 |
| 轉接器單次查詢 | 45 秒 |
| 同時進行的 AI 判讀 | 4 件，另可排隊 128 件。排不進去的案件標為 `failed` |
| 單次 AI 判讀 | 預設 60 秒，可在管道設定調整至 3,600 秒 |
| 停止服務時的等待 | 10 秒 |
