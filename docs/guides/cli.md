# Bloodhound CLI 與 Python API

> 註：本文件中 Dogstack v1 快照（DS-01 契約）、`SnapshotIndex` 與直接讀快照 JSON 的描述，將被 Dogstack ADR 0001（`~/workspace/dogstack/docs/adr/0001-rebuild-on-postgresql-entity-relation-model.md`）取代；改寫計畫見 [P3](../tracking/tasks.md#配合-dogstack-重建p3)。

Bloodhound 以固定 commit 的 Java 原始碼產生 Dogstack v1 快照，再用指定版本集合分析 API 欄位變更。使用 Python 3.10 以上及 JDK 17 以上。請將 `DOGSTACK_CHECKOUT` 指向含 `dogstack/` 的 Dogstack snapshot v1 工作樹，並從 Bloodhound 儲存庫根目錄執行。`-B` 避免 Python 在 Dogstack 工作樹寫入位元組碼快取。

## CLI

以下重播案例 A。`--commit` 應填入所掃描原始碼的完整 commit ID。

```sh
export PYTHONPATH="$DOGSTACK_CHECKOUT${PYTHONPATH:+:$PYTHONPATH}"
out=$(mktemp -d)
commit=$(git rev-parse HEAD)
for snapshot in catalog@1.0.0 summary@1.0.0 search@1.0.0; do
    python3 -B -m bloodhound extract --repo-root . \
        --config fixtures/bh-01/extract.json --snapshot "$snapshot" \
        --commit "$commit" -o "$out/$snapshot.json"
done
cat > "$out/scope.json" <<'JSON'
{
  "catalog@1.0.0": "catalog@1.0.0.json",
  "summary@1.0.0": "summary@1.0.0.json",
  "search@1.0.0": "search@1.0.0.json"
}
JSON
cat > "$out/change.json" <<'JSON'
{
  "providerSnapshot": "catalog@1.0.0",
  "operation": "GET /catalog/v1/items/{itemId}",
  "direction": "response",
  "field": "location",
  "kind": "remove"
}
JSON
python3 -B -m dogstack validate "$out/catalog@1.0.0.json" \
    "$out/summary@1.0.0.json" "$out/search@1.0.0.json"
python3 -B -m bloodhound analyze --scope "$out/scope.json" --change "$out/change.json"
```

`extract` 和 `analyze` 預設輸出 UTF-8 JSON 到標準輸出，可指定 `--output` 或 `-o`。`scope` 以選用版本的識別碼對應快照檔案，其相對路徑以 `scope.json` 所在目錄為基準。已選入但未建立索引的版本填 `null`。不同發布版本可以同時列入。`--max-depth` 預設 `16`，`--max-paths` 預設 `1000`，達上限時會列出未展開的邊界。`--model-available` 只設定報告中的模型狀態。

## Python API

```python
import subprocess
from pathlib import Path

from dogstack.snapshot import read_json

from bloodhound.analysis import analyze
from bloodhound.extractor import extract_java_snapshots

root = Path.cwd()
commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
config = read_json(root / "fixtures" / "bh-01" / "extract.json")
case = read_json(root / "fixtures" / "bh-01" / "case-e.json")
indexed = [item["id"] for item in case["commonSnapshots"] if item["indexed"]]
indexed += case["summarySelections"][2]
scope = extract_java_snapshots(root, config, indexed, commit=commit)
scope["archive@1.0.0"] = None
report = analyze(scope, case["change"], model_available=False)
```

`extract_java(root, config, snapshot_id, *, commit, bindings=None)` 回傳單一快照。`extract_java_snapshots` 共用一次 Java 分析，回傳以識別碼為鍵的快照字典。兩者皆透過 Dogstack 建立及驗證摘要。`analyze` 接收已授權的快照字典及變更物件，逐份驗證 Dogstack 快照。由呼叫端決定可見快照和部署版本集合。

### 變更與報告欄位

| 欄位 | 內容 |
|---|---|
| `providerSnapshot` | `scope` 中變更提供端的快照識別碼。 |
| `operation` | 操作 ID、`METHOD /route`，或非 HTTP 契約的操作名稱。可用 `version` 限定 API 版本。 |
| `direction`、`field` | `request` 或 `response`，搭配單一欄位名稱或路徑陣列。查詢參數範例為 `["query", "location"]`。 |
| `kind` | `remove`、`type_change`、`add_enum_value`、`semantic_change` 或 `retire`。`retire` 查詢整支操作，可省略方向與欄位。 |
| `value`、`example_response` | 新增列舉值的值與選填的重播回應。嚴格解析證據能核對該值時，報告會附上重播輸入。 |

`resolution` 記錄操作定位狀態及歧義候選。`results` 可依 `snapshot` 與 `operation` 分組，每列保留個別路徑、`status`、`reason`、`explanation`、`stop`。`affected`、`excluded`、`unknown` 分別對應有影響、已排除、待確認。每個 `hops` 項目有來源、去向、欄位用途與證據。`snapshots` 補上每個版本的 `repo`、`commit` 與內容摘要。`coverage_gaps` 列出索引與擷取缺口。`--max-paths` 計入待確認列，`limits.truncated` 指出報告是否還有未展開的候選。

### 擷取設定

| 設定 | 內容 |
|---|---|
| `repo`、`sources` | 儲存庫識別碼及其內部的 Java 檔案或目錄相對路徑。 |
| `operations` | Dogstack v1 操作清單，含提供者、協定、API 版本及欄位路徑。HTTP 路徑可用 `{name}` 表示完整路徑區段或區段內的變數，例如 `/data/Parcels('{key}')`。查詢參數另以 `inputs` 宣告。 |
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

### Dogstack v1 證據約定

- `call` 的 `source` 是消費端對外操作，`target` 是所呼叫的操作。`parameters.call_site` 以 repo 相對來源位置區分呼叫點，也保留經輔助方法進入的來源位置。
- `call` 的 `parameters.query` 保留可由來源確定且各執行分支一致的查詢參數值。
- `forward`、`derive` 以 `target` 記錄被消費欄位，`source` 記錄消費端的輸出或輸入欄位。若為後續請求，`parameters.sink` 記錄該呼叫點與送值路徑。`aliases`、`projection`、`expansions` 分別保留改名、投影與結構展開的證據。
- `parameters.response_complete` 或 `request_complete` 記錄該呼叫點的已知覆蓋。引擎還會核對相關缺口，才判定指定欄位能否排除。`deserialize` 的 `strict_enum` 證據帶接受的值與拒絕時的例外。

## 驗證

```sh
python3 -B -m unittest discover -s tests -v
sh fixtures/bh-01/verify.sh
```

測試核對案例 A–E 的路徑、來源、版本及停止理由，也驗證內嵌路由參數、Java 依賴、泛型回應鏈以及相關缺口。執行期重播涵蓋 D 的解析例外。 [A–E 人工對照與重播輸入](../../fixtures/bh-01/README.md)
