# Architecture explorer specification

English | [繁體中文](../../requirements/architecture-explorer.md)

[Main specification](spec.md) · [Design and interface contract](../architecture/architecture-explorer.md) · [Work breakdown](../../tracking/architecture-explorer.md) (Traditional Chinese) · [Glossary](../GLOSSARY.md)

The architecture explorer uses the same sign-in, environment, time, versions and read access as the workbench. Users can look up callers and callees without creating a case. The page is read-only. It writes no reports, does not judge field impact and does not use AI.

## Scenarios

The numbers match the [delivery record](../../tracking/architecture-explorer.md) (Traditional Chinese). For design and limits, see the [interface contract](../architecture/architecture-explorer.md).

| Scenario | Observable behavior |
|---|---|
| 1–7 Find an operation | `Ctrl K` or `⌘ K` focuses the search, Enter opens the first result, and the up and down arrows move between the search box and results. You can search by name, route, service or SAP module, filter by service and protocol, and sort by name, number of callers or number of callees. HTTP, RFC and UI features are listed with parallel versions and numbers of direct peers. When nothing matches, you can clear the filters and keep the sort order. |
| 8–17 Look up callers and callees | Enter an operation from the service overview, switch between callers, callees and both, and adjust the depth. The desktop 3D graph can be rotated, panned, zoomed and focused. Color shows the service, shape the protocol, and line style direct or inferred calls. Select a node to check its version, direct relations and available sources, and double-click to use it as the start. A fixed notice covers gaps and cut-off results. |
| 18–22 Look up internal methods | Only with source access can you expand a single operation when needed. It is traced from the entry to outbound calls, and marks inferred steps such as interface implementations and events, and locations that cannot be determined. When restricted, cross-service relations are still available. |
| 23–27 Share and continue | A link saves the scope, start and time, and access is checked again when it opens. The list and the graph have the same content, and support keyboard use, screen readers and copying text. HTTP and RFC operations can go to the workbench with the same version to create a case. Demo mode provides a synthetic graph and internal methods. |
| 28–29 Agent queries | A site can turn on a [separate read-only MCP](../guides/agents.md#agents-query-call-relations). The credential is bound to an existing reader and stops working on the next query after access is removed. Only operation search and cross-service tracing are offered. |

## Implementation decisions

- A separate dark page uses native Canvas 2D projection without frontend runtime packages. At widths up to 900 px there is only the list. Up to 600 px, names and values are arranged row by row, and expanded sources need no horizontal scrolling.
- Every request checks read access again. The server turns provider-to-consumer relations into call directions and leaves out pure field supply. The browser changes start, direction and depth on the reduced graph of that request and does not cache it for long. The CodeGraph of the same version is checked by `source_users` only when something is expanded.

## Acceptance scenarios

All data below is synthetic.

| Case | Stimulus | Expected observable result |
|---|---|---|
| O Direction | Start from `GET /orders/{id}` in the demo | Forward reaches only the SAP RFC. The first reverse level has billing, status, receipts, audit and the order details feature, and the second level adds the checkout feature. |
| P Aggregation | Several field uses between the same two operations | Only one line is drawn. The details list distinct source locations and the total. |
| Q Relations | Only a call, only field forwarding, only field supply, and a missing source location | In order: direct call, inferred, no line, inferred. |
| R Versions | A consumer has parallel versions, and the provider version is not set | Each selected version is its own node, and the unset provider connects to every selected version. |
| S Cycles and limits | Relations form a cycle and exceed the depth or node limit | Traversal finishes, and the page marks that some relations are not expanded. |
| T Gaps | A service is not indexed, or a callee is out of scope | The gap is shown, and the page always states that no line does not mean no call. |
| U Internal access | The operation is readable, but the user is not in `source_users` | Only the restricted state is shown, without method names, files or counts. The same applies when it is expanded again after access is removed. |
| V Internal start | The controller has a class-level route prefix and calls an implementation through an interface | The start is the correct controller method, and the line from interface to implementation is marked inferred. |
| W Joining internal and external | An internal method contains an outbound call location | The method connects to the downstream API. Outbound calls that cannot be located are listed separately. |
| X No index | The CodeGraph of the same version is missing or its hash does not match | The internal graph is shown as unavailable, and the cross-service graph works as usual. |
| Y Same list | Switch any graph to the list | The numbers of nodes and relations match, and searching, changing the start and viewing sources work with the keyboard alone. |
| Z Sharing | Open a copied link as another user | That user's read access is checked again, and the link gives no extra content. |

## Test decisions

HTTP and MCP replays cover direction, aggregation, removed access and limits. Adapter tests check the index of the same version and source access. Browser acceptance uses accessible names, list content and keyboard operation. For measurement, see the [acceptance commands](../../../.agent-rules/verification.md) (Traditional Chinese). For the same graph, Go and the page must agree on nodes, relations, order and limit notices.

## Out of scope

- Runtime traffic, latency, error rates or call counts.
- Relations through message queues, schedules and database access.
- Comparing the call graphs of two versions.
- Editing relations, adding notes or saving custom layouts in the explorer.
- Exporting images. For meeting notes, use links and lists for now.
- Architecture descriptions written by AI.
- New programming languages or extractors. Support follows the existing CI.
- Agent queries of internal methods. The explorer tools work on operations only.
