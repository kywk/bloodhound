# BH-01 public synthetic Java fixtures

English | [繁體中文](README.zh-TW.md)

This directory holds the fixed inputs and manual labels of cases A–E. `src/` is the source of the services and SDK used for extraction. `replay/` simulates HTTP calls in memory. `JsonHttpClient.get` takes a GET path with its query string and returns a decoded JSON object.

The [project CI](../../ci/README.md) runs this directory as an independent Java behavior check. Frontend and backend index tests use Raggle's [synthetic Nuxt and Spring services](../../docs/examples/ci/README.md#replay). The Go analyzer has its own matching [path tests](../../internal/impact/analyze_test.go) and [deployed version tests](../../internal/site/scope_test.go). The site uses a separate [order case](../../README.md).

Use JDK 17 or later. In an isolated copy under `~/workspace/`, set `TMPDIR` first and run from the root of the copy.

```sh
sh fixtures/bh-01/verify.sh
sh fixtures/bh-01/verify.sh D
```

The first command prints `A PASS` to `E PASS`, one per case. The second replays strict enum parsing alone. The Java replay checks output, call paths and exceptions. The manual labels below serve later acceptance of reverse lookup, snapshot coverage and report behavior when the model is unavailable.

## Fixed inputs

The provider is `GET /catalog/v1/items/{itemId}` of `catalog@1.0.0`. The replay uses `itemId=lantern-1`. The original response also has `title=Paper Lantern`, `location=North Pier` and `availability=AVAILABLE`. A, B, C and E remove `location` from the response. D extends the `availability` enum so that it can return `BACKORDERED`. The source is [CatalogService.item](src/example/bloodhound/bh01/CatalogService.java).

All snapshots below use the same provider. `service@version` is a synthetic service snapshot, and `/v1/` in an HTTP path is the API version.

| Case | Consumer snapshots and public operations |
|---|---|
| A | `summary@1.0.0` offers `GET /summary/v1/items/{itemId}` and `search@1.0.0` offers `GET /search/v1/items/{itemId}`. They call the same `catalog` operation directly, one with string concatenation and one with `String.format`. |
| B | The snapshots of A, plus `GET /title/v1/items/{itemId}` of `title@1.0.0` and `GET /dynamic/v1/items/{itemId}?field={fieldName}` of `dynamic@1.0.0`. |
| C | The snapshots of A, plus `GET /entry/v1/items/{itemId}` of `entry@1.0.0` and `GET /relay/v1/items/{itemId}` of `relay@1.0.0`. The callback variant uses `relay@2.0.0` for the same operation. `callback` is a query parameter for the replay. |
| D | `GET /sdk-title/v1/items/{itemId}` of `sdk-title@1.0.0` uses `strict-catalog-sdk@1.0.0`. |
| E | `summary@1.0.0` and `summary@2.0.0` offer the same `GET /summary/v1/items/{itemId}`. Also selected are `GET /sdk-proxy/v1/items/{itemId}` of `sdk-proxy@1.0.0` and the unindexed `archive@1.0.0`. |

## Expected paths for A–D

Arrows follow the direction in which the field travels. `response` is a response, and `query` is a query parameter of a later GET.

| Case | Path | Verdict, behavior and stopping point | Source |
|---|---|---|---|
| A | `catalog.response.location → summary.response.region` | **Affected**. `region` changes from `North Pier` to omitted. A ends at the public response of the summary. | `get("location")` and the `region` projection in [SummaryService.item](src/example/bloodhound/bh01/SummaryService.java) |
| A | `catalog.response.location → search → /index/v1/items?location=North+Pier` | **Affected**. The GET sent by search omits the `location` filter. The path ends at the outgoing `query.location`. `index` is a test stand-in in the replay. | `get("location")`, `URLEncoder.encode` and `http.get(indexPath)` in [SearchService.item](src/example/bloodhound/bh01/SearchService.java) |
| B | `catalog.response → title` | **Excluded**. Decoding reads only `title`, and the output projects only `title`. It decodes with or without `location` and ends at this projection. | [TitleService.decodeTitle, item](src/example/bloodhound/bh01/TitleService.java) |
| B | `catalog.response → dynamic.response.value` | **Needs review**. Both `location` and `title` can be the key at run time. It ends at `get(fieldName)`, where the source field is not fixed. | [DynamicFieldService.item](src/example/bloodhound/bh01/DynamicFieldService.java) |
| C | `catalog.response.location → summary.response.region → entry.response.region` | **Affected**. `region` of the entry changes from `North Pier` to omitted, and the path ends at the public response of the entry. | [SummaryService.item](src/example/bloodhound/bh01/SummaryService.java) and `get("region")` in [EntryService.item](src/example/bloodhound/bh01/EntryService.java) |
| C | `catalog.response.location → relay.response.item.location → entry.response.item.location` | **Affected**. Both hops keep the full catalog response in `item`, so after the removal the entry's `item` has no `location`. It ends at `item.location` in the public response of the entry. | [RelayService.item](src/example/bloodhound/bh01/RelayService.java) and `get("item")` in [EntryService.item](src/example/bloodhound/bh01/EntryService.java) |
| D | `catalog.response.availability →` SDK parsing in `sdk-title` | **Affected**. `Availability.valueOf` throws `IllegalArgumentException`. It ends at SDK parsing and the exception passed on to `sdk-title`. The business logic of `sdk-title` reads only `title`. | [StrictCatalogSdk.decode](src/example/bloodhound/bh01/StrictCatalogSdk.java) and [SdkTitleService.item](src/example/bloodhound/bh01/SdkTitleService.java) |

B keeps the two impacts of A. C keeps the direct impacts of A and extends them to the entry. The two entry paths of C belong to the same public operation and keep the sources of `region` and `item.location`, with the evidence for each hop, separately.

### C callback variant

`relay@2.0.0` adds `entry.response.item.location → relay.response.item.location`, which forms a loop with the original `relay → entry`. When a reverse lookup returns to the same snapshot, operation, direction, field and change condition, the back edge evidence is kept and that state is not expanded again. The query must finish, and both original source paths must still be traceable. The replay calls the entry with `callback=true`, and relay calls back with `callback=false`, so the real request calls back only once. The evidence is in [CallbackRelayService.item](src/example/bloodhound/bh01/CallbackRelayService.java) and [EntryService.item](src/example/bloodhound/bh01/EntryService.java).

The callback path `summary.response.region → entry.response.region → relay@2.0.0` can be excluded. The entry projects the field to `region`, and the callback reads and returns only `item`. [EntryService.java:14](src/example/bloodhound/bh01/EntryService.java#L14) · [CallbackRelayService.java:15](src/example/bloodhound/bh01/CallbackRelayService.java#L15)

### D failing input

Replay with this response to `GET /catalog/v1/items/lantern-1`. `StrictCatalogSdk.decode` should throw `IllegalArgumentException`. The control uses `AVAILABLE`, and `sdk-title` returns `{"title":"Paper Lantern"}`.

```json
{"id":"lantern-1","title":"Paper Lantern","location":"North Pier","availability":"BACKORDERED"}
```

## E versions, coverage and model state

Each input combines `commonSnapshots` with one of the `summarySelections` and is replayed with both states of `modelAvailability`. The three scopes select the old version, the new version and both versions deployed together. The report lists paths by the selected snapshots and keeps the snapshot identity and source of each summary verdict. [Version and coverage input for E](case-e.json)

| Snapshot | Verdict, behavior and stopping point | Source |
|---|---|---|
| `summary@1.0.0` | **Affected**. Follows `response.location → response.region` to the summary response, where `region` is omitted after the removal. | [SummaryService.item](src/example/bloodhound/bh01/SummaryService.java) |
| `summary@2.0.0` | **Excluded**. Response handling of the same public operation projects only `title` and ends there. | [SummaryServiceV2.item](src/example/bloodhound/bh01/SummaryServiceV2.java) |
| `sdk-proxy@1.0.0` | **Needs review**. The snapshot has the SDK interface and call site but not the implementation or operation mapping. It ends at `catalog.item(itemId)` and records an SDK parsing gap. | [UnmappedSdkService.CatalogSdk, item](src/example/bloodhound/bh01/UnmappedSdkService.java) |
| `archive@1.0.0` | **Needs review**. The version is selected, but its index was never built. It keeps a coverage gap for the snapshot and ends at the service snapshot boundary. | Snapshot scope of this case |

Replay the same E scope and change with the model available and unavailable. When the model is unavailable, the fixed analysis still shows its verdicts, sources and coverage gaps, and the model state is shown as unavailable.
