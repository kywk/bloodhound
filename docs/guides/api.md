# HTTP API

[English](../en/guides/api.md) | 繁體中文

[設定參考](configuration.md) · [判定規則](../architecture/overview.md#逐跳追查) · [Agent 工具](agents.md)

網頁使用的同源 API。正式站點的請求都須帶[站點身分標頭](configuration.md#站點身分標頭)，示範模式略過。寫入請求另須來自同源頁面，跨站請求回傳 403。

## 路徑

| 路徑 | 用途 |
|---|---|
| `GET /api/catalog` | 依 `environment`、含時區的 `at`、`versions` 和 `query` 取得可見操作、欄位與缺口。`versions` 是經 URL 編碼的 JSON。 |
| `GET /api/graph` | 依相同的 `environment`、`at` 與 `versions` 取得可讀操作的呼叫圖，供架構探索頁使用。只含操作、呼叫方向、依據與來源位置，不含欄位與節錄。格式見[設計](../architecture/architecture-explorer.md#跨服務圖契約)。 |
| `GET /api/graph/internals` | 以必填的 `service`、`operation`、`version`、`protocol`（`http` 或 `ui`）取得單一操作的內部方法。`state` 為 `available`、`restricted` 或 `unavailable`，僅轉接器設定的 `source_users` 可讀。格式見[設計](../architecture/architecture-explorer.md#內部圖契約)。 |
| `POST /api/reports` | 送出下例 JSON，回傳 201、報告 ID、固定分析和 AI 狀態。 |
| `GET /api/reports/{id}` | 重驗原使用者、固定版本和證據。撤權或無法核對時隱藏原報告。 |
| `GET /api/settings`、`PUT /api/settings` | 管理者讀取或整份取代專案設定，不回傳密鑰值。 |
| `POST /api/settings/test` | 管理者傳入單一 provider，測試獲准的端點，不推論、不建立任務。範圍見[管道指南](providers.md#基底網址與金鑰)。 |

## 建案請求

```json
{
  "environment":"demo",
  "operation":"sap:SD:Z_DEMO_ORDER",
  "version":"2026.12",
  "changes":[{"direction":"output","field":"ORDER.AMOUNT","kind":"semantic_change",
              "before":"未稅","after":"含稅","example":"100 改為 105"}],
  "mode":"off"
}
```

`kind` 支援 `add`、`remove`、`type_change`、`add_enum_value`、`semantic_change` 和單獨的 `retire`。省略 `mode` 時採用專案預設。可另附 `at` 與 `versions`，如 `{"billing":["1.4.0","2.0.0"]}`。每案最多 64 筆異動。

請求本文上限 512 KiB。寫入須使用 `application/json`，拒絕未知欄位及多個 JSON 值。`field` 上限 1,024 位元組，不能用 `*` 作變更欄位。`before`、`after`、`example` 各限 8,192 位元組。變更型別或新增列舉值必填 `after`。無效輸入回傳 400，未通過站點驗證回傳 401，非管理者存取設定回傳 403。應用程式錯誤本文為 `{"error":"說明","code":"代碼","params":{}}`，`params` 只在句子帶有數值時出現。

## 回應欄位

目錄回傳 `project`、`user`、`admin`、`demo`、`environment`、`at`、`environments`、`modes`、`defaultMode`、`operations`、`gaps`、`gapCodes`。操作欄位見[契約格式](contracts.md#檔案格式)。建案與重開共用以下報告欄位。

| 欄位 | 格式與語意 |
|---|---|
| `id`、`created`、`request` | 32 位小寫十六進位 ID、RFC 3339 建立時間、補齊環境、時間、固定版本和判讀模式的原請求。 |
| `paths[]` | `status` 為 `affected`、`excluded` 或 `unknown`。含 `reason`、選填 `risk`、從 0 起算的變更索引陣列 `changes`、含起點的 `hops`。`reasonCode`、`reasonParams` 與 `riskCode`、`riskParams` 為選填的[句子代碼](#句子代碼)。 |
| `paths[].hops[]` | `service`、`operation`（操作名稱）、`version`、`field`、`use`（用途說明）及選填 `useCode`、`evidenceId`。 |
| `evidence[]`、`gaps[]`、`gapCodes[]` | 證據含 `id`、`service`、`version`、`file` 與適用的 `line`、`symbol`、`excerpt`。缺口為字串陣列，`gapCodes` 與它同序。 |
| `stats` | `services`、`apis`、`features` 與 `affected`、`excluded`、`unknown`。計數規則見[逐跳追查](../architecture/overview.md#逐跳追查)。 |
| `ai` | `status` 及通過核對的[判讀欄位](providers.md#送件與回覆)。不得回傳私有工作紀錄、憑證或 MCP 授權碼。 |

`mode` 可為 `off`、`llm`、`a2a` 或 `corgi`。停用或無證據時 `ai.status` 為 `off` 或 `no_evidence`。只對 `queued`、`running` 輪詢。成果通過引用驗證才標為 `ready`，其他狀態為 `failed`、`uncertain`、`canceled`、`invalid`、`restricted` 或 `rejected`。重啟與受理不明時依[查件規則](providers.md#逾時重啟與查件)處理。

## 句子代碼

伺服器產生的中文句子另附穩定代碼與參數，供介面翻譯。清單見 [server-messages.json](../../tests/server-messages.json)，由測試與程式比對。

- 中文欄位維持原樣，呼叫端可忽略代碼。沒有代碼、代碼未知或舊報告，直接顯示中文。
- `gapCodes` 每項為 `{"code","params"}`，外部文字沒有代碼時為 `{}`。沒有任何代碼時省略整個欄位。
- 參數只含該句已經寫出的值。契約檔提供的 `risk` 沒有代碼。
- MCP 工具與 AI 送件資料不含代碼。

## 快取與壓縮

建立與讀取報告會傳回 `ETag`。網頁在 AI 判讀期間及點開來源時，可帶 `If-None-Match` 重查。伺服器先核對當下讀權與證據，通過且內容相同才回應 304。撤權或證據已變更時回應 404 並清除畫面上的報告。維持 `Cache-Control: no-store`，代理不可自行回覆快取內容。

所有 `/api/` 回應都是 `no-store`。本站頁面的請求（`Sec-Fetch-Site: same-origin`）若接受 gzip，1,400 位元組以上的回應會壓縮。代理須原樣轉送 `Sec-Fetch-Site`、`Accept-Encoding`、`If-None-Match` 與回應的 `Vary`，不要另外壓縮 `/api/`。

網頁資源（含 `locales/` 語言包）不含專案資料，登入前即可讀取。`/v/<雜湊>/` 下的腳本、樣式與語言包可由瀏覽器長期保存，HTML 每次以 ETag 確認，換版後立即生效。代理若採路徑白名單，除了 `/`、`/explore.html` 與 `/brand/`，還要放行 `/v/`。
