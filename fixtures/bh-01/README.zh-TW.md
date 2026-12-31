# BH-01 公開合成 Java fixtures

[English](README.md) | 繁體中文

本目錄提供 A–E 的固定輸入與人工標記。`src/` 是供擷取的服務與 SDK 原始碼，`replay/` 在記憶體內模擬 HTTP 呼叫。`JsonHttpClient.get` 接收 GET 路徑與查詢字串，回傳已解碼的 JSON 物件。

[專案 CI](../../ci/README.zh-TW.md) 執行本目錄的獨立 Java 行為對照。前後端索引測試另使用 Raggle 的 [Nuxt 與 Spring 合成服務](../../docs/examples/ci/README.zh-TW.md#重播)。Go 分析器另有[對應的路徑測試](../../internal/impact/analyze_test.go)和[部署版本測試](../../internal/site/scope_test.go)。網站使用另一組[訂單案例](../../README.zh-TW.md)。

使用 JDK 17 以上，在 `~/workspace/` 內的隔離副本先設定 `TMPDIR`，從副本根目錄執行。

```sh
sh fixtures/bh-01/verify.sh
sh fixtures/bh-01/verify.sh D
```

第一個指令會逐案顯示 `A PASS` 到 `E PASS`，第二個單獨重播嚴格列舉解析。Java 重播驗證輸出、呼叫路徑及例外。下列人工標記供後續驗收反查、快照涵蓋率與模型不可用的報告行為。

## 固定輸入

提供端為 `catalog@1.0.0` 的 `GET /catalog/v1/items/{itemId}`。重播使用 `itemId=lantern-1`，原始回應另含 `title=Paper Lantern`、`location=North Pier`、`availability=AVAILABLE`。A、B、C、E 移除回應的 `location`。D 將 `availability` 的列舉擴充為可收到 `BACKORDERED`。來源見 [CatalogService.item](src/example/bloodhound/bh01/CatalogService.java)。

下列快照皆使用相同的提供端。`service@版本` 表示合成服務快照，HTTP 路徑中的 `/v1/` 表示 API 版本。

| 案例 | 消費端快照與對外操作 |
|---|---|
| A | `summary@1.0.0` 提供 `GET /summary/v1/items/{itemId}`，`search@1.0.0` 提供 `GET /search/v1/items/{itemId}`。兩者分別以字串串接和 `String.format` 直接呼叫 `catalog` 的同一操作。 |
| B | A 的快照加上 `title@1.0.0` 的 `GET /title/v1/items/{itemId}`、`dynamic@1.0.0` 的 `GET /dynamic/v1/items/{itemId}?field={fieldName}`。 |
| C | A 的快照加上 `entry@1.0.0` 的 `GET /entry/v1/items/{itemId}`、`relay@1.0.0` 的 `GET /relay/v1/items/{itemId}`。回呼變體使用 `relay@2.0.0` 提供同一操作。`callback` 為重播用的查詢參數。 |
| D | `sdk-title@1.0.0` 的 `GET /sdk-title/v1/items/{itemId}` 使用 `strict-catalog-sdk@1.0.0`。 |
| E | `summary@1.0.0`、`summary@2.0.0` 提供同一個 `GET /summary/v1/items/{itemId}`，另選入 `sdk-proxy@1.0.0` 的 `GET /sdk-proxy/v1/items/{itemId}` 與未索引的 `archive@1.0.0`。 |

## A–D 預期路徑

箭頭依欄位傳遞方向排列。`response` 表示回應，`query` 表示後續 GET 的查詢參數。

| 案例 | 路徑 | 判定、行為與停止點 | 來源 |
|---|---|---|---|
| A | `catalog.response.location → summary.response.region` | **有影響**。`region` 從 `North Pier` 變為省略。A 的範圍止於摘要的對外回應。 | [SummaryService.item](src/example/bloodhound/bh01/SummaryService.java) 的 `get("location")` 及 `region` 投影 |
| A | `catalog.response.location → search → /index/v1/items?location=North+Pier` | **有影響**。搜尋送出的 GET 省略 `location` 篩選參數。此路徑止於送出的 `query.location`，`index` 是重播中的測試替身。 | [SearchService.item](src/example/bloodhound/bh01/SearchService.java) 的 `get("location")`、`URLEncoder.encode` 及 `http.get(indexPath)` |
| B | `catalog.response → title` | **已排除**。解碼只讀 `title`，輸出也只投影 `title`。有無 `location` 都能解碼，止於此投影。 | [TitleService.decodeTitle、item](src/example/bloodhound/bh01/TitleService.java) |
| B | `catalog.response → dynamic.response.value` | **待確認**。`location` 和 `title` 都可作為執行期鍵值。止於來源欄位未定的 `get(fieldName)`。 | [DynamicFieldService.item](src/example/bloodhound/bh01/DynamicFieldService.java) |
| C | `catalog.response.location → summary.response.region → entry.response.region` | **有影響**。入口的 `region` 從 `North Pier` 變為省略，止於入口對外回應。 | [SummaryService.item](src/example/bloodhound/bh01/SummaryService.java) 與 [EntryService.item](src/example/bloodhound/bh01/EntryService.java) 的 `get("region")` |
| C | `catalog.response.location → relay.response.item.location → entry.response.item.location` | **有影響**。兩跳都保留完整目錄回應於 `item`，移除後入口的 `item` 少了 `location`。止於入口對外回應的 `item.location`。 | [RelayService.item](src/example/bloodhound/bh01/RelayService.java) 與 [EntryService.item](src/example/bloodhound/bh01/EntryService.java) 的 `get("item")` |
| D | `catalog.response.availability → sdk-title` 的 SDK 解析 | **有影響**。`Availability.valueOf` 拋出 `IllegalArgumentException`，止於 SDK 解析及其向 `sdk-title` 傳播的例外。`sdk-title` 的業務邏輯只取 `title`。 | [StrictCatalogSdk.decode](src/example/bloodhound/bh01/StrictCatalogSdk.java) 與 [SdkTitleService.item](src/example/bloodhound/bh01/SdkTitleService.java) |

B 保留 A 的兩筆影響，C 保留 A 的直接影響並延伸至入口。C 的兩條入口路徑屬於同一對外操作，分別保留 `region` 與 `item.location` 的來源及各跳證據。

### C 回呼變體

`relay@2.0.0` 加入 `entry.response.item.location → relay.response.item.location`，與原本 `relay → entry` 的傳遞形成迴圈。反查回到相同快照、操作、方向、欄位及變更條件時，保留回邊證據並停止展開該狀態。預期查詢有限結束，兩條原始來源路徑仍可回查。重播以 `callback=true` 呼叫入口，relay 回呼時帶 `callback=false`，因此實際請求只回呼一次。證據見 [CallbackRelayService.item](src/example/bloodhound/bh01/CallbackRelayService.java) 與 [EntryService.item](src/example/bloodhound/bh01/EntryService.java)。

`summary.response.region → entry.response.region → relay@2.0.0` 的回呼路徑可排除。入口將欄位投影為 `region`，回呼只解讀並回傳 `item`。[EntryService.java:14](src/example/bloodhound/bh01/EntryService.java#L14) · [CallbackRelayService.java:15](src/example/bloodhound/bh01/CallbackRelayService.java#L15)

### D 失敗輸入

以這筆 `GET /catalog/v1/items/lantern-1` 的回應重播，預期在 `StrictCatalogSdk.decode` 拋出 `IllegalArgumentException`。對照組使用 `AVAILABLE`，`sdk-title` 成功回傳 `{"title":"Paper Lantern"}`。

```json
{"id":"lantern-1","title":"Paper Lantern","location":"North Pier","availability":"BACKORDERED"}
```

## E 版本、涵蓋率及模型狀態

每組輸入以 `commonSnapshots` 搭配一組 `summarySelections`，分別重播 `modelAvailability` 的兩種狀態。三組範圍分別選入舊版、新版與同時部署的兩個版本。報告依所選快照列出路徑，且保留各版摘要判定的快照身分與來源。[E 的版本與涵蓋率輸入](case-e.json)

| 快照 | 判定、行為與停止點 | 來源 |
|---|---|---|
| `summary@1.0.0` | **有影響**。沿 `response.location → response.region` 到摘要回應，`region` 隨移除而省略。 | [SummaryService.item](src/example/bloodhound/bh01/SummaryService.java) |
| `summary@2.0.0` | **已排除**。同一對外操作的回應處理只投影 `title`，止於此投影。 | [SummaryServiceV2.item](src/example/bloodhound/bh01/SummaryServiceV2.java) |
| `sdk-proxy@1.0.0` | **待確認**。快照提供 SDK 介面及呼叫點，實作與操作映射缺失。止於 `catalog.item(itemId)`，並記錄 SDK 解析缺口。 | [UnmappedSdkService.CatalogSdk、item](src/example/bloodhound/bh01/UnmappedSdkService.java) |
| `archive@1.0.0` | **待確認**。版本已選入，索引狀態為未建立。保留快照層級涵蓋率缺口，止於服務快照邊界。 | 本案例的快照範圍 |

以相同 E 範圍與變更輸入重播模型可用及不可用兩種狀態。模型不可用時仍可查看固定分析的判定、來源與涵蓋率缺口，模型狀態顯示為不可用。
