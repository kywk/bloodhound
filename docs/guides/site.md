# 部署 Bloodhound

使用 GitLab 發布時，先參考[程式包與主機設定](../../ci/README.md)。站點設定和報告需放在版本目錄之外。下列命令供隔離副本本機啟動使用。

## 站點身分與設定

從[站點範本](../examples/site.example.json)開始。範本引用合成資料與保留網域。請在部署端私有位置建立副本，更換專案、帳號、授權、資料來源和允許的目的地。所有相對路徑從程序工作目錄解析。每個專案可設定多份 `sources`，以及一組 [Raggle 轉接器命令](../../adapters/README.md)。兩者至少提供一種。站點設定檔、轉接器、索引與對照檔限受信任的管理者更新。

```sh
go build -o .local/bloodhound .
.local/bloodhound -listen 127.0.0.1:8765 -site .local/site.json -data .local/site-data
```

由服務管理員預先注入 `proxyKeyEnv` 所指的隨機密鑰。站點反向代理處理 TLS、登入、專案選擇和所有 `/api/` 請求。它必須先移除外部傳入的同名標頭，再從已驗證的身分設定以下標頭，密鑰不得傳給瀏覽器。

| 標頭 | 值 |
|---|---|
| `Authorization` | `Bearer` 加一個空格及站點代理密鑰 |
| `X-Bloodhound-Project` | `projects[].id`，例如 `demo` |
| `X-Bloodhound-User` | 站點核對後的使用者識別碼，例如 `analyst` |

`readers` 中的 `reader` 可建案及讀取自己的報告。`admin` 另可設定、測試和啟用專案 AI。管理者無法透過報告網址讀取其他使用者的案件。`environments` 第一項是預設環境。後端只接受本機迴路 IP，反向代理須在相同主機或網路命名空間。靜態網站預設使用網域根目錄。

`destinations` 綁定模式、完整基底 URL 與金鑰環境變數名稱，Corgi 另比對 `project` 和 `alias`，`project` 填 Corgi 的正式 ID，不可用 slug。若核准內網 HTTPS 位址，在該筆目的地加上 `"private":true`。後台只允許使用這些組合。`settings` 可設定初始 `defaultMode` 與 `providers`，格式見[管道指南](providers.md)。後台儲存後，資料目錄中的專案設定優先，每次使用仍會重新核對目的地。若已撤銷其中的目的地，先由維運端修正或移出不再有效的設定檔。

## SAP 契約及映射

`sources` 是專案所有讀者都獲准讀取的資料，包含可提供給已啟用 AI 的節錄。不得將它當成繞過 Raggle 的快照匯入方式。只放離線 RFC 契約、已審核的私有對照，或獨立的合成案例。Raggle 已提供的 HTTP 操作無須在此重複宣告。

以下範例將一個 SAP 輸出欄位對應到由 Raggle 提供的 HTTP 操作。消費端的 `version` 應替換為該操作實際的完整 Git SHA。完整合成格式見 [catalog.json](../../fixtures/go-demo/catalog.json)。

```json
{
  "operations": [{
    "id": "erp-demo:SD:Z_DEMO_ORDER", "service": "erp-demo", "protocol": "sap",
    "module": "SD", "name": "Z_DEMO_ORDER", "version": "2026.12",
    "environment": "demo", "start": "2026-12-01T00:00:00+08:00",
    "fields": [{"direction":"output","path":"ORDER.AMOUNT","type":"decimal"}]
  }],
  "edges": [{
    "from":"erp-demo:SD:Z_DEMO_ORDER", "upstream":"2026.12",
    "to":"demo-orders:GET /orders/{id}", "version":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "direction":"output", "field":"ORDER.AMOUNT", "target":"amount",
    "use":"forward", "file":"OrderClient.java", "line":42
  }],
  "gaps":[]
}
```

- 操作的 `id` 需能區分不同系統，搭配 `version` 唯一。`protocol` 為 `sap`、`http` 或 `ui`。`start` 含起點，`end` 不含終點。省略區間代表持續有效。`candidate:true` 需指定才選入。靜態與 Raggle 來源使用不同服務名稱。
- `direction` 支援 `input`、`output`、`changing`、`tables`。使用 `ITEMS[].PRICE` 這類能辨識結構的欄位路徑。`upstream` 指提供端版本，未指定代表經核對可適用於全部提供端版本。每一條映射都要明列消費端版本。
- `forward` 傳遞到 `target`，整包透傳以 `field` 和 `target` 均為 `*` 表示。`derive` 表示衍生值，`request` 表示後續輸入參數。`display`、`branch`、`validate` 表示顯示、條件或驗證。只有 `read` 或 `unknown` 時不確定實際效果。
- `strict` 搭配 `accepts` 表示可接受的值或型別。`field:"*"` 與 `strict` 表示拒絕未知欄位。`ignore`、`tolerant` 只有在已核對解析相容、未使用且未傳遞時才可宣告 `complete:true`。`group` 標記同一版操作內共同使用的欄位。`risk` 可記錄有證據的語意變更風險。
- 證據需具備 `file`，另有正整數 `line` 或非空 `symbol`。`excerpt` 為選用。缺少可核對位置時仍可傳遞已知映射，結果列為待確認。

## 案件與管理 API

| 路徑 | 用途 |
|---|---|
| `GET /api/catalog` | 依 `environment`、含時區的 `at`、`versions` 和 `query` 取得可見操作、欄位與缺口。`versions` 是經 URL 編碼的 JSON。 |
| `GET /api/graph` | 依相同的 `environment`、`at` 與 `versions` 取得可讀操作的呼叫圖，供架構探索頁使用。只含操作、呼叫方向、依據與來源位置，不含欄位與節錄。格式見[設計](../architecture/architecture-explorer.md#跨服務圖契約)。 |
| `GET /api/graph/internals` | 以必填的 `service`、`operation`、`version`、`protocol`（`http` 或 `ui`）取得單一操作的內部方法。`state` 為 `available`、`restricted` 或 `unavailable`，僅轉接器設定的 `source_users` 可讀。格式見[設計](../architecture/architecture-explorer.md#內部圖契約)。 |
| `POST /api/reports` | 送出下例 JSON，回傳 201、報告 ID、固定分析和 AI 狀態。 |
| `GET /api/reports/{id}` | 重驗原使用者、固定版本和證據。撤權或無法核對時隱藏原報告。 |
| `GET /api/settings`、`PUT /api/settings` | 管理者讀取或整份取代專案設定，不回傳密鑰值。 |
| `POST /api/settings/test` | 管理者傳入單一 provider，測試獲准的端點，不推論、不建立任務。範圍見[管道指南](providers.md#基底網址與金鑰)。 |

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

請求本文上限 512 KiB。寫入須使用 `application/json`，拒絕未知欄位及多個 JSON 值。`field` 上限 1,024 位元組，不能用 `*` 作變更欄位。`before`、`after`、`example` 各限 8,192 位元組。變更型別或新增列舉值必填 `after`。無效輸入回傳 400，未通過站點驗證回傳 401，非管理者存取設定回傳 403。應用程式錯誤本文為 `{"error":"說明"}`。

目錄回傳 `project`、`user`、`admin`、`demo`、`environment`、`at`、`environments`、`modes`、`defaultMode`、`operations`、`gaps`。欄位與版本見上方 SAP 範例。建案與重開共用以下報告欄位。

| 欄位 | 格式與語意 |
|---|---|
| `id`、`created`、`request` | 32 位小寫十六進位 ID、RFC 3339 建立時間、補齊環境、時間、固定版本和判讀模式的原請求。 |
| `paths[]` | `status` 為 `affected`、`excluded` 或 `unknown`。含 `reason`、選填 `risk`、從 0 起算的變更索引陣列 `changes`、含起點的 `hops`。 |
| `paths[].hops[]` | `service`、`operation`（操作名稱）、`version`、`field`、`use`（用途說明）及選填 `evidenceId`。 |
| `evidence[]`、`gaps[]` | 證據含 `id`、`service`、`version`、`file` 與適用的 `line`、`symbol`、`excerpt`。缺口為字串陣列。 |
| `stats` | `services`、`apis`、`features` 與 `affected`、`excluded`、`unknown`。計數規則見[逐跳追查](../architecture/overview.md#逐跳追查)。 |
| `ai` | `status` 及通過核對的[判讀欄位](providers.md#送件與回覆)。不得回傳私有工作紀錄、憑證或 MCP 授權碼。 |

`mode` 可為 `off`、`llm`、`a2a` 或 `corgi`。停用或無證據時 `ai.status` 為 `off` 或 `no_evidence`。只對 `queued`、`running` 輪詢。成果通過引用驗證才標為 `ready`，其他狀態為 `failed`、`uncertain`、`canceled`、`invalid`、`restricted` 或 `rejected`。重啟與受理不明時依[查件規則](providers.md#逾時重啟與查件)處理。

網站的「時間與版本」可逐筆加入服務及候選版本，或貼上整份 JSON。套用時會一併納入尚未按「加入版本」的輸入。同一服務的相同版本只會加入一次。

建立與讀取報告會傳回 `ETag`。網頁在 AI 判讀期間及點開來源時，可帶 `If-None-Match` 重查。伺服器先核對當下讀權與證據，通過且內容相同才回應 304。撤權或證據已變更時回應 404 並清除畫面上的報告。維持 `Cache-Control: no-store`，代理不可自行回覆快取內容。

所有 `/api/` 回應都是 `no-store`。本站頁面的請求（`Sec-Fetch-Site: same-origin`）若接受 gzip，1,400 位元組以上的回應會壓縮。代理須原樣轉送 `Sec-Fetch-Site`、`Accept-Encoding`、`If-None-Match` 與回應的 `Vary`，不要另外壓縮 `/api/`。

網頁資源不含專案資料。`/v/<雜湊>/` 下的腳本與樣式可由瀏覽器長期保存，HTML 每次以 ETag 確認，換版後立即生效。代理若採路徑白名單，除了 `/`、`/explore.html` 與 `/brand/`，還要放行 `/v/`。

更新 `sources` 檔時，先寫入同目錄的暫存檔再更名。下一次請求會重新解析，不必重啟。

首次開啟工作台或架構探索遇到 401 時，請先登入企業站點，再按「重新驗證身分」重載原連結。右上「更多功能」可核對工作區與站點帳號。專案管理者可在影響分析工作台從此處開啟「AI 設定」。

架構探索頁為 `/explore.html`，與工作台使用相同的登入代理。複製的連結含起點與資料時間，開啟時仍依開啟者的身分重新查詢。`sources` 的對照若用於補充呼叫關係，每筆關聯都視為消費端直接呼叫提供端，缺少 `file` 與 `line` 或 `symbol` 時列為推論。

報告網址為 `/?report=<id>`。單一 Go 程序使用私有資料目錄，以暫存檔同步再更名保存報告、任務 ID 和設定。檔案含證據與執行狀態，須限制存取、設定保留期限與備份。不同程序不要共用同一個寫入目錄。切換資料來源或刪除歷史快照可能使原報告無法重新驗證。

## 升級至 Rudy 版本

判讀管道改用 Rudy 後，設定與報告格式不變，不需轉換。升級前先盤點在途工作，否則變更設定會使未完成的案件成為 `restricted`。

1. **建置環境**　升級至 Go 1.26 以上，並確認建置主機能取得 `go.mod` 指定的 Rudy 版本。
2. **停止收件**　在站點代理暫時拒絕 `POST /api/reports`，保持舊版執行與報告讀取。
3. **盤點**　以服務帳號執行下列唯讀命令，參數為 `-data` 目錄。輸出只含專案、報告 ID、管道、狀態及有無任務 ID。

```sh
python3 - /var/lib/bloodhound <<'PY'
import json, pathlib, sys
for path in sorted(pathlib.Path(sys.argv[1]).glob("*/reports/*.json")):
    r = json.loads(path.read_text())
    state = r["Report"]["ai"]["status"]
    if state in ("queued", "running", "uncertain"):
        print(r["Project"], r["Report"]["id"], r["Provider"]["mode"], state, "task" if r["Task"] else "no-task")
PY
```

4. **等待清空**　重複盤點，直到沒有 `queued` 與 `running`。`uncertain` 不會自動重查，請用報告 ID 作為訊息識別碼，與來源人工對帳。
5. **停止舊版並備份**　複製站點設定與資料目錄。
6. **修正 Corgi Project**　將 `destinations`、`settings.providers` 及資料目錄中 `<專案>/settings.json` 的 slug 改為相同的正式 ID。
   同時檢查各管道網址，主機名稱含底線（`_`）時須先改用其他名稱。新版不接受，會使該專案的設定無法讀取。
7. **啟用新版**　依[部署流程](../../ci/README.md#單機部署)切換，由管理者逐一測試連線，以合成案件核對判讀後恢復收件。Corgi Agent 須提供執行回條。

無法等到清空時，不要變更這些案件使用的管道設定。新版啟動後依下表處理，任何情況都不會重送已開始的工作。

| 停止時的狀態 | 新版的處理 |
|---|---|
| `queued` | 尚未送件，重新核對授權後送出一次。Corgi 若仍使用 slug 會在送件前失敗。 |
| `running`，有任務 ID | 以原設定的目標查件。設定已變更或撤權時標為 `restricted`。 |
| `running`，沒有任務 ID，Corgi | 依原訊息識別碼查回。查無時標為 `uncertain`。 |
| `running`，沒有任務 ID，其他管道 | 標為 `uncertain`，由人員對帳。 |

需要回復時，先停止收件並清空新版的在途工作，再切回舊程式包。正式 ID 在舊版同樣有效。

## 外部 Agent 補查證據

Bloodhound 先向外部 Agent 的 A2A 介面送件。若設定 `mcpKeyEnv`，封包另含本案 `mcpGrant`。站點代理須將 `/mcp/{project}` 單獨轉發，保留 Agent 的 Bearer 憑證，禁止代填網站代理密鑰。各專案使用不同的 Agent 密鑰，與 A2A 出站金鑰分開。Agent 由部署端預先取得 MCP 位址與密鑰。

MCP Streamable HTTP 工具 `read_impact_evidence` 接受 `reportId`、`mcpGrant` 和選填的 `evidenceId`。省略證據 ID 時回傳本案的已授權證據。後端只接受執行中的外部 A2A 案件，每次重新核對原使用者及來源。任務完成、失敗或撤權後無法讀取。此服務不接收外部 A2A 派工。

## Agent 查詢呼叫關係

選用功能，讓需求討論用的 Agent 直接搜尋操作並追查呼叫關係，不需先建立變更案。在專案加入 `explorer`，未設定時端點維持關閉。

```json
{"explorer": {"keyEnv": "BH_EXPLORER_TOKEN", "user": "analyst"}}
```

1. 選一位 `readers` 中的使用者。Agent 能看到的操作與該使用者相同，建議使用專供 Agent 的讀者帳號，並在 Raggle 給予最小受眾。持有此金鑰的人都能看到這個範圍。
2. 由服務管理員注入 `keyEnv` 所指的隨機密鑰。它不得與 `proxyKeyEnv`、`mcpKeyEnv`、`destinations` 或其他專案的 `explorer` 共用變數，否則站點設定無效。不同變數也須使用不同的密鑰值。
3. 站點代理單獨轉發 `/mcp/{project}/explore`，保留 Agent 的 Bearer 憑證，禁止代填網站代理密鑰。
4. 在 Agent 的 MCP 設定填入該位址與密鑰，使用 Streamable HTTP。

| 工具 | 用途 |
|---|---|
| `search_operations` | 以 `query` 搜尋操作，最多 50 筆，並回傳總數、採用的 `environment` 與 `at`。 |
| `trace_calls` | 以搜尋結果的 `id` 與 `version` 為 `operation` 與 `version`，查看呼叫端、被呼叫端或兩者。可帶入相同的 `environment` 與 `at`。 |

回應只含操作、呼叫方向、依據、來源位置與缺口，不含內部方法、欄位與節錄。工具為唯讀。每次呼叫都重新讀取目錄，將使用者移出 `readers` 或在 Raggle 撤權後，下一次呼叫即失效。移除 `explorer` 或更換密鑰可單獨停用 Agent。輸入與輸出格式見[設計](../architecture/architecture-explorer.md#agent-查詢第三批選配)。
