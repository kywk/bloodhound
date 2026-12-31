# Raggle v3 唯讀轉接器

[English](README.md) | 繁體中文

Go 服務每次以已驗證的使用者身分呼叫一次 `knowledge.py`。需要 Python 3.12、與資料庫 migrations 同版的 Raggle Python client 及其既有依賴（含 psycopg 3）。不需要 SAP 連線。轉接器不匯入或修改知識，Raggle client 每次讀取仍會寫入既有的存取稽核。

## 站點設定

在 Go 專案設定中指定固定命令，例如下列陣列。將第二個檔案參數交由站點管理者維護，對服務帳號唯讀。禁止從 HTTP 請求指定命令、設定檔、DSN、索引或原始碼路徑。

```json
{"adapter":["/opt/bh/bin/python3","-B","/opt/bh/adapters/knowledge.py","/etc/bh/knowledge.json"]}
```

下例為獨立的 `knowledge.json`。使用已登記的消費者登入角色，須具備 `dogstack_app` 且受 RLS 限制。管理者另在程序環境設定 `DEMO_READER_DSN`。不在設定檔內放密碼。

```json
{
  "projects": {
    "demo": {
      "project": "demo",
      "workspace": "demo-space",
      "consumer": "bh-demo",
      "purpose": "impact-analysis",
      "dsn_env": "DEMO_READER_DSN",
      "services": ["demo-catalog", "demo-summary", "demo-web"],
      "search_mode": "hybrid",
      "bundle_root": "/srv/demo/bundles",
      "source_users": ["reader"],
      "excerpt_users": []
    }
  }
}
```

- 外層鍵是 Go 專案 ID，內層 `project` 是 Raggle 專案 ID，省略時沿用外層鍵。`purpose` 預設為 `impact-analysis`。Go 端負責驗證登入、專案與使用者，不應讓使用者直接存取此命令。
- 每個 stdin 僅傳一個 JSON 物件。未指定版本的服務依 `environment` 與含時區的 RFC3339 時間解析，省略時間時取當下。保留並存的已發布快照，缺漏時列出缺口。可在 `versions` 指定站點服務的完整小寫 Git SHA 陣列，包含有權讀取的預覽版。不可用空陣列表示最新版。
- `query` 有值時，依 Raggle 命中結果將操作、功能或命中欄位的所屬操作往前排。搜尋結果以每版前 100 筆為限。預設 `hybrid` 會依 Raggle 的 `RAGGLE_EMBED_*` 設定將查詢文字送至配置的向量端點，向量不可用時可降為文字檢索。若不得傳送查詢文字，設定 `lexical`。圖查詢獨立列舉每版各類最多 5,000 個可見實體，超限標示缺口。

```json
{"project":"demo","user":"reader","environment":"demo","at":"2026-02-01T08:00:00+08:00","versions":{"demo-summary":["bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"]},"query":"總額"}
```

stdout 只有 `operations`、`edges`、`gaps` 組成的 JSON，有缺口時另附同序的 `gapCodes`。無法核對讀權或執行失敗時回傳空目錄與通用缺口，不回顯底層錯誤。每條邊的 `upstream` 固定提供端版本，`version` 固定消費端版本。功能保留 v3 ID，協定為 `ui`。Go 端合併另行授權的靜態契約及用途對照。

## 內部方法查詢

請求含 `"view":"internals"` 時，改為讀取單一操作的內部呼叫，由 [internals.py](internals.py) 處理。`protocol` 為 `http` 或 `ui`，版本須為完整小寫 Git SHA。

```json
{"view":"internals","project":"demo","user":"reader","service":"demo-orders","operation":"demo-orders:GET /orders/{id}","version":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","protocol":"http"}
```

轉接器先透過 Raggle 核對操作讀權，再核對 `source_users`，通過後才開啟同版 CodeGraph。因此列入 `source_users` 的使用者除了啟用來源分析，也能看到類別、方法、檔案名稱與行號。不在名單時只回傳 `restricted`，不透露索引是否存在。操作不可讀、索引不符或無法確認唯一入口時回傳 `unavailable`。回應格式與走訪上限見[設計](../docs/architecture/architecture-explorer.md#內部圖契約)。

## 同版 CI 證據

由管理者掛載受信任且不可變的 [CI 產物](../docs/examples/ci/README.zh-TW.md)。目錄為 `<bundle_root>/<service>/<commit>/<run>/`，同一版可有多次建置。讀取時依序檢查專案 `bundles` 指定路徑、`published.json`、`preview.json`、commit 目錄的直接清單，最後才接受唯一含清單的 run。指定路徑的格式為 `"bundles":{"demo-summary":{"完整 SHA":"/srv/demo/指定的目錄"}}`。若選擇紀錄有誤或清單雜湊不符，保留缺口，不改猜另一份產物。若預覽與正式使用不同儲存根目錄，請分開配置站點專案或明確指定已核准的預覽目錄。校驗碼只驗證內容配對，站點須另行確保發布者及掛載來源可信。

1. 先透過 Raggle 重新檢查部署與實體可見性，固定整組版本查詢關聯。操作與欄位只取自可見節點，位置只取自可讀的關聯證據。原始快照無法擴大授權。
2. 比對 `manifest.json` 的身分、`snapshot.json` 的檔案 SHA-256 和 Raggle `SnapshotRef.content_digest`。無法配對時保留 Raggle 結果，停用該版 CI 補充。CodeGraph 須標為 complete 且通過檔案雜湊比對。SQLite 使用 `mode=ro&immutable=1`，索引缺漏時保留缺口。
3. `uses` 和 `call` 產生反向候選。Spring 的多段呼叫取末端出站位置。欄位關聯保留 `forward`、`derive`、`validate`。已宣告或審查的 `supplies` 轉成 `request`。只有推測、讀取或反序列化證據時保留 `unknown`，不推定顯示、嚴格解析或排除。Go 以消費端版本定位證據，若關聯證據由其他快照持有，轉接器只列缺口。

### 選用的 evidence.json

可由同一次受信任的 CI 在清單旁另存 `evidence.json`。CI 範例的 `build --include-sources` 會產生此檔及引用的來源，用 `--mappings` 在建置時合入核准的對照。新建置的 `evidence.json` 也受清單校驗，請勿事後修改。以下雜湊欄位請換成檔案實際的 64 位小寫十六進位 SHA-256。示範的 `evidence_id` 也須換成快照關聯上的證據 ID。

```json
{
  "service": "demo-summary",
  "commit": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "snapshot_sha256": "snapshot.json 的檔案 SHA-256",
  "sources": {"src/main/java/Summary.java": "該版來源檔的 SHA-256"},
  "mappings": [{
    "status": "reviewed",
    "evidence_id": "java-call:src/main/java/Summary.java:143",
    "from": "demo-catalog:GET /catalog",
    "to": "demo-summary:GET /summary",
    "direction": "output",
    "field": "amount",
    "use": "derive",
    "target": "gross",
    "group": "金額換算"
  }]
}
```

- `mappings` 只能補充可讀呼叫的欄位用途，證據 ID、兩端操作及欄位須相符。僅接受 `reviewed` 或確定性擷取的 `extracted`。對照與群組文字須可向該呼叫的讀者公開。不得以對照檔另行指定來源位置或節錄。可用 `*` 表示整包。支援 `forward`、`derive`、`display`、`branch`、`request`、`unknown`、`strict`、`tolerant`、`ignore`、`validate`。
- 經審核的 `reviewed` 對照可附 `accepts` 字串陣列記錄允許值或型別。只有已核對完整解析與使用行為的 `strict`、`ignore`、`tolerant` 才能設定 `complete:true`。未審核的對照不會帶入這兩項。
- `sources` 指向同一目錄下 `source/<證據相對檔名>`。僅 `source_users` 列出的專案原始碼讀者可啟用來源分析與[內部方法查詢](#內部方法查詢)，亦列於 `excerpt_users` 才回傳最多 240 字的單行節錄。兩者預設皆空。僅列入有權讀取該專案全部補充來源的使用者，節錄須適合報告所使用的判讀管道。
- Vue 可辨識 `<script setup>` 的直接 await 綁定，以及範本插值與簡單條件。Spring 以 CodeGraph 的 `nodes` 方法範圍與 Raggle 符號核對出站點。查無 CodeGraph 節點時透過 Raggle `get` 核對同版同檔唯一可讀的方法範圍。可辨識直接回傳、簡單條件、單欄 `Map.of` 改名與常數運算。動態鍵、跨方法資料流及不支援的語法保留候選，另由 CI 提供可查證對照。

## 合成測試

在已確認的隔離副本執行。工作目錄、`HOME`、`TMPDIR`、快取、Python 環境、Node 依賴和資料庫皆應位於本次 `~/workspace/` 測試目錄。預先設定 `PYTHONDONTWRITEBYTECODE=1`，讓擷取器的子程序也沿用。

```sh
python3 -B -m unittest discover -s adapters -p 'test_*.py' -v
go build -o .local/bloodhound .
BH_TEST_SERVER="$PWD/.local/bloodhound" python3 -B adapters/postgres_smoke.py -v
```

第二個命令需要一次性空白 PostgreSQL 叢集，已套用 Raggle migrations 並啟用所需擴充。以 `BH_TEST_ADMIN_DSN` 提供可匯入資料、建立登入角色及授予 `dogstack_app` 的管理連線，須允許同一主機以新角色登入。未設定時跳過。使用同版 Raggle 原始碼安裝，需包含 `extractors/`、已安裝 Nuxt 擷取器依賴、Node.js 20 以上和 PATH 中的 CodeGraph CLI。

腳本建立三個合成服務，以真實 Nuxt、Spring 擷取器及 CI `write_bundle` 產生快照和索引。驗證部署查詢、欄位計算與顯示、內部方法、版本固定，以及移出 `source_users` 和撤銷受眾後的重查。指定 `BH_TEST_SERVER` 時另透過 Go 服務串聯合成 SAP 契約、兩支 HTTP API 與一個前端功能，核對重開報告及撤權拒讀。測試自行移除暫存目錄，角色及資料由測試主機管理者隨專用叢集一併清理。勿在共用叢集執行。
