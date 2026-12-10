# Bloodhound 以固定 commit 的 Java 原始碼產生 Dogstack v2 快照，並從 PostgreSQL 讀取經授權的知識。執行環境使用 Python 3.12、JDK 21 及支援版本集合查詢的 Dogstack Python 套件。資料庫須套用 Dogstack 的 V6 migration。若用原始碼執行，設定 `PYTHONPATH="$HOME/workspace/dogstack"` 並在已安裝 Dogstack 相依套件的環境執行。

## 擷取並匯入

先由管理者登記資料集、各服務的 CI 角色，以及用途為 `impact-analysis` 的消費系統讀者。角色設定及資料集範例見 `~/workspace/dogstack/docs/guides/consumer-migration.md`。在 Bloodhound 根目錄執行以下命令，`DOGSTACK_DSN` 指向提供端服務的 CI 連線。

```sh
mkdir -p local
commit=$(git rev-parse HEAD)
python3 -B -m bloodhound extract --repo-root . \
    --config fixtures/bh-01/extract.json --snapshot catalog@1.0.0 \
    --commit "$commit" -o local/catalog.snapshot.json
python3 -B -m dogstack import local/catalog.snapshot.json
python3 -B -m dogstack promote --service catalog --commit "$commit"
```

`extract_java(root, config, snapshot_id, *, commit, bindings=None)` 回傳通過 Dogstack 驗證的快照。`extract_java_snapshots` 共用一次 Java 分析，回傳以擷取設定識別碼為鍵的快照字典。匯入後由 Dogstack 管理內容摘要與版本。

## 反查欄位

`BLOODHOUND_DSN` 指向消費系統的讀者連線。宿主將已驗證的 Corgi metadata 寫入 `local/grant.json`，包含 `user_id`、`project`、`workspace`、`task` 及含時區的 `expires_at`。範例假設 catalog、summary 和 search 已正式化。

```sh
cat > local/change.json <<'JSON'
{
  "providerSnapshot": "catalog",
  "operation": "GET /catalog/v1/items/{itemId}",
  "direction": "response",
  "field": "location",
  "kind": "remove"
}
JSON
python3 -B -m bloodhound analyze --snapshot catalog --snapshot summary --snapshot search \
    --consumer demo-bloodhound --grant local/grant.json --change local/change.json
```

`--snapshot service` 使用最新正式快照，`--snapshot service@commit` 固定完整 commit。重複指定可以選入平行版本。部署查詢使用 `--environment`、`--at`（含時區）及各候選 `--service`。查詢上限由 `--max-depth` 與 `--max-paths` 控制。CLI 預設輸出 UTF-8 JSON 到標準輸出，也可用 `-o` 存檔。

Python 呼叫端同樣使用讀者連線、已驗證的 metadata 和快照版本參照。

```python
from bloodhound.analysis import analyze
from bloodhound.knowledge import Scope, Version, connect, reader_from_grant

reader = reader_from_grant(verified_grant, "demo-bloodhound")
scope = Scope({service: Version(service) for service in ("catalog", "summary", "search")})
with connect(reader_dsn) as connection:
    report = analyze(connection, reader, scope, change)
```

### 變更與報告欄位

| 欄位 | 內容 |
|---|---|
| `providerSnapshot` | 選定範圍中提供端的版本識別碼。 |
| `operation` | Dogstack 操作 ID、`METHOD /route`，或擷取設定的操作名稱。可用 `version` 限定 API 版本。 |
| `direction`、`field` | `request` 或 `response`，搭配單一欄位名稱或路徑陣列。查詢參數範例為 `["query", "location"]`。 |
| `kind` | `remove`、`type_change`、`add_enum_value`、`semantic_change` 或 `retire`。`retire` 查詢整支操作，可省略方向與欄位。 |
| `new_type` | 型別變更後的 Dogstack 型別，例如 `string`、`boolean`、`int32` 或 `enum:["OPEN","CLOSED"]`。 |
| `value`、`example_response` | 新增列舉值的值與選填的重播回應。嚴格解析證據能核對該值時，報告會附上重播輸入。 |

`resolution` 記錄操作定位狀態及歧義候選。`results` 可依 `snapshot` 與 `operation` 分組，每列保留個別路徑、`status`、`reason`、`explanation`、`stop`。`affected`、`excluded`、`unknown` 分別對應有影響、已排除、待確認。每個 `hops` 項目有來源、去向、欄位用途與證據。`snapshots` 補上每個版本的 `repo`、`commit` 與內容摘要。`coverage_gaps` 列出索引與擷取缺口。`--max-paths` 計入待確認列，`limits.truncated` 指出報告是否還有未展開的候選。

### 擷取設定

| 設定 | 內容 |
|---|---|
| `repo`、`sources` | 儲存庫識別碼及其內部的 Java 檔案或目錄相對路徑。 |
| `operations` | HTTP 操作清單，含提供者、方法、路由樣板及欄位路徑。用 `audiences` 指定受眾，可由頂層繼承。用 `effect` 指定讀寫效果，省略時填 `write`。HTTP 路徑可用 `{name}` 表示完整路徑區段或區段內的變數，例如 `/data/Parcels('{key}')`。查詢參數另以 `inputs` 宣告。 |
| `snapshots` | 選用版本別名對應 `service` 和 `handlers`。`handlers` 以操作 ID 對應 Java `method` 和選填的 `parameters`。`parameters` 以 Java 參數名稱對應請求欄位路徑。 |
| `http_clients` | 以完整 Java 方法簽章配置 HTTP 客戶端。設定 `method` 和選填的 `url_argument`（從 0 算起），或用 `operation` 指定部署端已知的 SDK 操作映射。 |
| 客戶端的 `response` | `decoded_map` 對應 `java.util.Map`，`decoded_record` 對應能讀到原始碼的 record。這兩個值表示部署端已確認客戶端提供解碼結果及其欄位對應。預設 `opaque` 會保留解析缺口。 |

方法簽章格式為 `完整類別名#方法(抹除泛型後的參數型別,...)`。巢狀類別以 `.` 分隔。以固定 `operation` 映射 SDK 時，請求參數的映射仍列為待確認。完整示例見公開擷取設定。 [BH-01 擷取設定](../../fixtures/bh-01/extract.json)

JDK 分析會辨識 `+`、`String.format` 的字串及日期引數、`MessageFormat` 的編號引數及引號、`StringBuilder` 和 `StringBuffer`。來源證據涵蓋 `try` 的成功與例外分支、已辨識的記錄呼叫、Java record、原始碼可確認的 Lombok 存取器，以及顯式的泛型型別權杖。唯一可見的介面實作可供擷取，報告同時標出待確認的部署繫結。動態鍵值、未解析路由、無法確認的建構式及控制流程會留下定位點與原因。

### Java 依賴與部署映射

`java.classpath` 接受固定版本的 JAR 或已編譯類別目錄，`java.sourcepath` 接受用於型別辨識的 Java 原始碼目錄。相對路徑以 `--repo-root` 為基準。快照來源位置取自 `sources` 指定的檔案。擷取過程停用 annotation processor。部署端可在擷取設定中指定下列選項。

| 設定 | 用途 |
|---|---|
| `java.accessors` | 以方法簽章對應 `path`。回應名稱與 Java 方法名稱不同時可指定欄位路徑，再選填 `type` 供後續型別判讀。 |
| `java.wrappers` | 以方法簽章對應 `argument` 和 `path`，將指定參數投影到回應包裝的欄位。 |
| `java.passthrough` | 以方法簽章對應 `{"input":"receiver"}` 或 `{"input":2}`，表示實際傳回接收者或指定參數。 |
| `java.dispatch`、`java.logging` | 分別指定介面方法的部署實作與可辨識的記錄方法。實作須能以來源核對覆寫關係。 |
| `java.type_tokens` | 追加可從呼叫點取出泛型型別參數的權杖類別全名。 |
| `http_clients` 的 `response_methods` | 指定該客戶端回應鏈各方法的 `path`。`[]` 保留根來源，`type_argument` 取用指定參數的實際型別權杖。 |

方法簽章也可使用 `類別全名#方法/參數數量`。這代表部署設定適用於該類別符合參數數量的呼叫。參數位置從 `0` 算起。以下另外配置一個合成客戶端的回應鏈。

```json
{
  "example/shipping": {
    "java": {
      "passthrough": {"example.wire.Client#header/1": {"input": "receiver"}}
    },
    "http_clients": {
      "example.wire.Client#get(java.lang.String)": {
        "response_methods": {
          "execute": {"path": []},
          "asBean/1": {"path": [], "type_argument": 0}
        }
      }
    }
  }
}
```

這份 JSON 可透過 `extract --java-config`、Python API 的 `bindings`，或 `BLOODHOUND_JAVA_CONFIG` 載入，依 `repo` 合併設定並納入設定摘要。

### Dogstack v2 證據約定

- `call` 的 `source` 是消費端對外操作，`target` 是所呼叫的操作。`parameters.call_site` 以 repo 相對來源位置區分呼叫點，也保留經輔助方法進入的來源位置。
- `call` 的 `parameters.query` 保留可由來源確定且各執行分支一致的查詢參數值。
- 讀取、轉傳、衍生、驗證與解析關聯會連結欄位實體。回應從提供端欄位流向消費端欄位。有來源證據的本機讀取或解析也會建成欄位觀測。
- Dogstack 證據保存來源行號、投影及別名。Bloodhound 的 Java 擷取來源保存呼叫點、覆蓋範圍與傳遞語意。既有欄位宣告可用 `field_types.input` 或 `field_types.output` 明列型別，鍵使用 `query.location` 等欄位路徑。

欄位型別不確定時記為 `unknown`。分析器以固定版本的 `schema_field.type` 對照變更後的型別與消費端有證據支持的型別。列舉值使用 `enum:` 加 JSON 字串陣列。只有 `string` 的欄位，其列舉相容性列為待確認。

## 驗證

```sh
python3 -B -m unittest discover -s tests -v
sh fixtures/bh-01/verify.sh
```

設定 `BLOODHOUND_TEST_DSN` 指向可建立拋棄式資料庫的本機 PostgreSQL 管理連線。測試核對案例 A–E 的路徑、來源、版本及停止理由，也驗證內嵌路由參數、Java 依賴、泛型回應鏈以及相關缺口。執行期重播涵蓋 D 的解析例外。 [A–E 人工對照與重播輸入](../../fixtures/bh-01/README.md)
