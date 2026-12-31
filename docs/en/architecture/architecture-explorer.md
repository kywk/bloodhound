# Architecture explorer design

English | [繁體中文](../../architecture/architecture-explorer.md)

[Architecture overview](overview.md) · [Specification](../requirements/architecture-explorer.md) · In Traditional Chinese: [work breakdown](../../tracking/architecture-explorer.md) · [ADR 0008](../../adr/0008-architecture-explorer.md) · [ADR 0009](../../adr/0009-internal-call-visibility.md)

The cross-service graph, the internal graph and the optional agent queries are all implemented. For status, see the [task list](../../tracking/tasks.md) (Traditional Chinese). To change an interface, change this document before the code.

## Data flow

```mermaid
flowchart LR
    UI["Architecture explorer page"] -->|"GET /api/graph"| GO["Go service"]
    UI -->|"Expand one operation: GET /api/graph/internals"| GO
    GO --> AUTH["Site identity and project access"]
    AUTH --> LOAD["Existing catalog loading and version selection"]
    LOAD --> SRC["Offline contracts and mappings"]
    LOAD --> AD["Raggle adapter"]
    AD --> RG["Raggle versioned knowledge"]
    LOAD --> PROJ["Convert to call direction, basis and aggregates"]
    PROJ --> UI
    AUTH --> INT["Internal graph query"]
    INT --> AD2["Raggle adapter internals"]
    AD2 --> READ["Check read access and source_users"]
    READ --> CG["CodeGraph of the same version"]
    CG --> INT
    INT --> UI
    UI -->|"Take the operation and version along"| CASE["Change case"]
```

```mermaid
sequenceDiagram
    actor U as User
    participant W as Architecture explorer page
    participant G as Go service
    participant A as Adapter
    participant R as Raggle
    participant C as CodeGraph of the same version
    U->>W: Open the page or a shared link
    W->>G: GET /api/graph (environment, time, versions)
    G->>A: Existing catalog query
    A->>R: Read as the user
    R-->>A: Readable operations and relations
    A-->>G: operations, edges, gaps
    G-->>W: nodes, links, gaps
    U->>W: Change start, direction, depth
    Note over W: Traverses in the browser without new requests
    U->>W: Expand internal methods
    W->>G: GET /api/graph/internals
    G->>A: view=internals
    A->>R: Check read access again and get evidence
    A->>A: Check source_users and artifact hashes
    A->>C: Traverse down from the entry method
    A-->>G: State, nodes and relations
    G-->>W: available, restricted or unavailable
```

## Component responsibilities

Go projects the catalog into the cross-service graph. The adapter provides relation labels and the authorized internal graph. The browser traverses and displays. `relation` is only for the explorer. It must not enter analysis results, or original reports would fail when they are checked again.

## Cross-service graph contract

`GET /api/graph` accepts `environment`, `at` and `versions`, with the same format and error handling as `GET /api/catalog`. The browser does the searching, and `query` does not filter the response. The example keeps only two nodes and renumbers the indexes.

```json
{
  "project": "demo", "user": "demo", "demo": true,
  "environment": "demo", "environments": ["demo"],
  "at": "2026-12-25T00:00:00Z",
  "nodes": [
    {"id": "sap:SD:Z_DEMO_ORDER", "service": "ERP-demo", "protocol": "sap",
     "module": "SD", "name": "Z_DEMO_ORDER", "version": "2026.12"},
    {"id": "orders:GET /orders/{id}", "service": "orders", "protocol": "http",
     "name": "GET /orders/{id}", "version": "2.1.0"}
  ],
  "links": [
    {"caller": 1, "callee": 0, "basis": "call", "siteCount": 6,
     "sites": [{"file": "OrderClient.java", "line": 2}, {"file": "OrderClient.java", "line": 3},
               {"file": "OrderClient.java", "line": 4}, {"file": "OrderClient.java", "line": 5},
               {"file": "OrderClient.java", "line": 6}, {"file": "OrderClient.java", "line": 7}]}
  ],
  "gaps": []
}
```

- `caller` and `callee` are indexes into `nodes`. A node is unique by `id` and `version`. Nodes are sorted by service, name, version and ID, and relations by caller and callee, so the same data gives the same response.
- `sites` are deduplicated and sorted by file, line and symbol, at most 20 per relation. `siteCount` keeps the total after deduplication.
- Fields and excerpts are not returned. Empty sets return `[]`. When there are gaps, [`gapCodes`](../guides/api.md#sentence-codes) follows in the same order. The internal graph does the same.
- The page computes the numbers of callers and callees from distinct peer nodes.

### How relations are judged

The adapter adds `relation` to every edge.

| Raggle relation | `relation` | Call graph |
|---|---|---|
| `uses`, `call` | `call` | Direct call |
| `forward`, `derive`, `validate`, `read`, `deserialize` | `flow` | Inferred when there is no `call` |
| `supplies` | `supply` | Not drawn. It means that a response field can supply a parameter of another operation, and neither side calls the other |
| Not set in a static mapping | Empty | Treated as `call`, because the consumer in a mapping is defined as the caller |

1. `To` with `Version` is the caller, and `From` with `Upstream` is the callee. When `Upstream` is empty, it connects to every selected provider version.
2. After `supply` is removed, relations are aggregated by caller and callee.
3. If the group has a `call` with a `file` and a positive line number or symbol, `basis` is `call`. Otherwise it is `inferred`.
4. If the callee is outside the selected scope, no made-up node is created. One gap is added: "Some calls have a provider outside the current scope".

`knowledge.read` currently removes a general edge at the same location as a specific use. If the removed edge is a `call`, its `call` label must move to the edge that stays, or a direct call would be downgraded to inferred. No extra edge may be kept for this, because that would change existing impact analysis.

## Internal graph contract

`GET /api/graph/internals` accepts `service`, `operation`, `version` and `protocol`, all required. `protocol` is `http` or `ui`. After identity is verified, wrong parameters return 400, and everything else returns 200 with a `state`. The example shows the order entry and its first call. For the full demo, see the [internal graph](../../../fixtures/go-demo/internals.json).

```json
{
  "state": "available", "entry": 0, "truncated": false,
  "nodes": [
    {"name": "demo::OrderController::get", "kind": "method", "file": "OrderController.java", "line": 7, "endLine": 9},
    {"name": "demo::OrderService::load", "kind": "method", "file": "OrderService.java", "line": 4, "endLine": 4}
  ],
  "links": [{"caller": 0, "callee": 1, "basis": "call", "lines": [8]}],
  "gaps": []
}
```

| `state` | Condition | Content |
|---|---|---|
| `available` | Read access, the index of the same version and the entry were confirmed | Nodes and relations |
| `restricted` | The operation is readable, but the user is not in `source_users` | Empty sets, without revealing whether an index exists |
| `unavailable` | The operation is not readable, the service is not from the adapter, the index is missing or does not match, the entry cannot be located or the query failed | Empty sets and a gap without internal details |

Go sends the request below through stdin, with the existing command, 45-second limit and masked errors. Requests without `view` behave as before.

```json
{"view":"internals","project":"demo","user":"reader","service":"demo-orders","operation":"demo-orders:GET /orders/{id}","version":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","protocol":"http"}
```

The order is fixed, and it stops at the first step that fails.

1. Check that the service is on the site list and the version is a full SHA.
2. Read the operation of that version as the reader with Raggle `get`. HTTP maps to `operation`, and a UI feature maps to `feature`.
3. Check `source_users`. If this fails, return `restricted`. No build artifact has been opened yet.
4. Check the hashes of the manifest, snapshot and CodeGraph with `bundle_for`.
5. Locate the entry from the `file` and `line` of the operation's evidence. Take the smallest `method` or `function` that contains the line, then a `component`, and finally the `file`. Skip OpenAPI evidence without a line and evidence whose ID contains `:call-scan:`, which is a call site. If several pieces of evidence point to different entries, return `unavailable`.
6. Follow `edges.kind = 'calls'` down from the caller, up to 8 levels, 300 nodes and 1,000 relations. Beyond that, `truncated` is true.

- When `provenance` is empty, `basis` is `call`. Otherwise it is `inferred`. CodeGraph 1.6.7 was confirmed to mark interface implementations and Vue events as `heuristic`.
- Do not match operations by CodeGraph's `route` names. In tests, Spring routes did not include the class-level prefix.
- Only relative paths are returned. A node with an absolute path or `..` is dropped and listed as a gap. Docstrings, signatures, excerpts and CodeGraph IDs are not returned.
- Several call lines between the same two nodes are merged in `lines`.

The page compares the `sites` of cross-service relations with the file and line range of internal nodes, and connects the smallest range to the downstream API. Locations that do not match, and the part of `siteCount` beyond `sites`, are listed as outbound calls that could not be located, and the original line from the start to that API is kept.

Only the start can be expanded. The entry method comes after the start, other methods go right by traversal level, and callees move further right. The page keeps the limits of 300 nodes and 1,000 relations and gives internal methods priority. Collapsing, changing the start or reloading drops the internal data, and expanding again checks read access again.

Demo mode reads `fixtures/go-demo/internals.json`, which holds synthetic responses looked up by operation ID and version. Anything not listed returns `unavailable`.

## Frontend

| File | Responsibility |
|---|---|
| `web/explore.html`, `web/explore.css` | Page structure and dark theme |
| `web/explore.js` | Loading, URL state, search, lists and details |
| `web/explore-parts.js` | Stateless labels, table rows, sources and list text |
| `web/graph-model.js` | Pure functions: indexes, traversal, service summary, joining internal and external calls. Does not touch the DOM |
| `web/graph-view.js` | Layout, projection, drawing, picking and camera |

### State and URL

The URL parameters are `environment`, `at`, `versions`, `service`, `focus`, `version`, `direction`, `depth` and `view`. A copied link includes the `at` returned by the server, so that others see the same point in time. The expanded state of the internal graph is not in the URL.

- Without a start, the page shows the service overview. Nodes are services, and lines summarize cross-service relations. Calls between operations of one service are only counted in the details.
- Selecting a service shows its operations and their direct peers. Selecting an operation makes it the start.
- Forward follows callees, and reverse follows callers. Both is the union of two traversals and never changes direction on the way, so that unrelated APIs that share an upstream are not pulled in. Candidate relations include every line between included nodes, within the display limit.
- The default is both directions with depth 3, adjustable from 1 to 8. At most 300 nodes and 1,000 relations are shown, kept breadth first. On each level, callees come before callers. The outbound relations of each node are listed in the order the nodes were included. With exactly 1,000 relations, the original order stays. Beyond that, the first 1,000 are taken from near to far by the absolute level of the farther end, with the original order for equal distance. The page marks when depth or number cut something off.
- **Create change case** opens `/?environment=…&at=…&versions=…&operation=…&version=…` and pins the service version of the operation with `versions`. The workbench selects the operation after loading. A UI feature cannot be the start of a change, so the button is disabled with an explanation.

### 3D graph

- It uses Canvas 2D with perspective projection. The start is in the center, callers on the left and callees on the right. The X axis is layered by signed depth, and Y and Z come from a fixed number of repulsion and attraction steps. Initial positions come from a hash of the node ID, so the same input gives the same layout.
- The start is gold with a double ring and a gold label. Services are colored by the legend. Beyond 8, the rest share a neutral color. Lines use the color of the calling service. HTTP and services are spheres, SAP is a diamond, frontends are rounded squares and internal methods are small dots. Node size grows with the number of relations on screen. Direct calls are solid lines and inferred ones dashed, both with arrows.
- Nodes use prerendered textures with gloss and glow, and distant nodes are darker. The star background and the direction marker at the lower left turn with the view. The marker points toward the callees.
- The canvas fills the center, with the title, legend and view tools on top. The catalog and details can be collapsed separately.
- Drag to rotate, right-drag or `Shift`-drag to pan, scroll to zoom, click for details and double-click to use a node as the start. Buttons offer auto-rotate, pausing the flow, zooming in and out, focus and reset.
- Labels are placed in the order start, selected, neighboring and distance. Each tries below, above and both sides of the node, and the later one is hidden if they still overlap.
- Dots move along the lines from caller to callee and can be paused at any time. Beyond 300 relations, only the flow of the selected node is shown. When paused without auto-rotate, the canvas is redrawn only for interaction, transitions or size changes. With `prefers-reduced-motion`, transitions, flow and auto-rotate are off.
- The canvas has an accessible name with the numbers of nodes and relations. Everything is also available in the list view. At widths up to 900 px, only the list is shown, without the graph or the switch. Up to 600 px, names and values are paired row by row, the copy link shares a row with navigation, and depth buttons are 40 px. `view` in the URL is kept for wider screens.
- With 300 nodes and 1,000 relations, the first layout and drawing are measured on the acceptance host. The target median is 200 ms, and 16.7 ms for redrawing while dragging. If a target is missed, record the measured value and lower the display limit.

A fixed notice beside the legend says that no line does not mean no call, and that dynamic calls and services without an index may be missing.

## Agent queries (third batch, optional)

A project can have an optional `explorer` with `keyEnv` and `user`. The key variable must not be shared with the site proxy, the case MCP, a review destination or another project's `explorer`, or the site settings are invalid. `user` must be in `readers`. Otherwise the endpoint returns 401, but the site is not affected. Removing the reader therefore closes only the agent queries of that project. The endpoint is `/mcp/{project}/explore`, and every call loads the catalog again as that user.

| Tool | Input | Output |
|---|---|---|
| `search_operations` | `query`, optional `environment` and `at` | Up to 50 operations, numbers of direct peers, the total and gaps |
| `trace_calls` | `operation`, `version`, optional `direction`, `depth`, `environment` and `at` | Nodes, relations, gaps and limit state by the same rules as the page |

- The search rules match the page. They compare only operation identifiers, names, services, modules and versions, not fields.
- `direction` defaults to `both`, and `depth` defaults to 3 within 1 to 8. A value outside the range returns an error and is not corrected.
- Both tools return the `environment` and `at` they used. Pass them to `trace_calls` to trace the versions you saw in the search.
- `caller` and `callee` in `links` are indexes into the `nodes` of that response. A negative `level` in `nodes` is on the caller side, and a positive one is on the callee side.
- Traversal exists twice, in Go's [walk.go](../../../internal/site/walk.go) and the browser's [graph-model.js](../../../web/graph-model.js). Tests compare nodes, relations, order and limit state one by one on the same synthetic graphs. Change both together.

Internal methods, fields and excerpts are not provided, and candidate versions cannot be chosen. Without `explorer`, the endpoint returns 401, also in demo mode. The existing case evidence endpoint and its access are unchanged.

## Security and failure handling

| Situation | Behavior |
|---|---|
| Identity or project does not match | 401, with the usual site verification |
| Environment, time or versions are malformed | 400. The current view stays and you can retry |
| The adapter times out or access is removed | Earlier data is not shown as the new result, and a general error is listed |
| An older response arrives late | It is dropped. The last request counts |
| The internal graph is restricted or unavailable | The cross-service graph stays, and only the details explain it |
| Source text contains markup | It is shown as a text node. No HTML is inserted |

Logs must not record operation names, files, methods or user queries.
