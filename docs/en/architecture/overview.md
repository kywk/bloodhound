# Bloodhound architecture

English | [繁體中文](../../architecture/overview.md)

[Product specification](../requirements/spec.md) · [Technology choices](../../../.agent-rules/tech-stack.md) (Traditional Chinese) · [Configuration](../guides/configuration.md) · [API](../guides/api.md) · [Architecture explorer contract](architecture-explorer.md) · [AI channel contract](../guides/providers.md)

## Services and indexes

The [CI/CD](../../examples/ci/README.md) of each service builds a code relation index and searchable service knowledge from the same source version. The Go service queries the set of versions the user may read, and keeps sources and unresolved locations. The diagram shows the confirmed responsibilities. For development status, see the [task list](../../tracking/tasks.md) (Traditional Chinese).

```mermaid
flowchart LR
    CI["Frontend and backend CI/CD"] --> CG["Centrally stored CodeGraph indexes"]
    CI --> KB["Raggle versioned knowledge and search"]
    EN["Services add their own knowledge, optionally through an LLM gateway"] -.-> CI
    CD["CD records the versions really deployed"] --> S
    RFC["SAP modules and RFC contracts"] --> S["Operation and version selection"]
    KB --> S
    UI["Web change case with several fields"] --> S
    S --> GO["Go hop-by-hop tracing and combined checks"]
    CG --> GO
    KB --> GO
    GO --> R["Statistics, paths, evidence and gaps"]
    GO --> AI["Approved review data"]
    AI --> LLM["LLM endpoint set by an administrator"]
    AI -->|Bloodhound sends the case through A2A| EXT["External agent"]
    EXT -->|looks up evidence when needed| MCP["Bloodhound MCP tools"]
    AI --> CORGI["Agent published in Corgi"]
    LLM --> V["Check current read access, versions and citations"]
    EXT -->|A2A review result| V
    CORGI --> V
    V --> R
```

1. The [server boundary](../../adr/0001-go-server.md) covers queries, analysis, reports and background work. The retired Python v2 needs no migration.
2. [Versioned indexes](../../adr/0002-versioned-service-indexes.md) separate search candidates from checking field uses. Even when a model finds no candidate, relations and coverage must still be checked.
3. [SAP RFC contracts](../../adr/0003-offline-rfc-contracts.md) must be matched one by one with evidence of real calls. A module name only helps selection and does not prove a downstream dependency.
4. [Verdicts and AI](../../adr/0004-evidence-and-ai.md) are separate. When a forwarding relation is known, tracing continues along the mapping even if the effect on that hop is not confirmed yet.
5. The [AI integration boundary](../../adr/0005-ai-integration-boundaries.md) separates knowledge enrichment in CI from change case reviews. All three review methods are bound to the same original case, versions and access scope.
6. [Deployment and coverage](../../adr/0006-deployments-and-index-coverage.md) choose versions by the time they were really in effect. Whether knowledge can be found and whether something is deployed are stated separately.

### Two release flows

For an analyzed service, the [index job](../../examples/ci/README.md) produces private artifacts of each build from a fixed Git version. Raggle decides which data can be read. The selection record only decides which CI manifest of a version is compared. The service's own CD reports when frontends and backends really go live and offline. The service retries its own failed index and AI jobs.

The [project pipeline](../../../ci/README.md) builds Bloodhound. The deployment unit is the Go executable, the adapter and the reference tools. Site data, the Python environment, indexes and reports are stored separately. If a deployment fails, it switches back to the old package, and the database and deployment events stay as they were.

### Change case review

The Go server first saves the original report and the evidence of each path, then prepares review data with the old and new rules. Progress and results can be read at the original report URL. The server must tell apart work that was not sent, unclear acceptance, running, completed, failed and canceled. AI never changes the original verdicts, and a review whose citations cannot be verified is not used.

| Method | Confirmed responsibilities |
|---|---|
| Direct LLM | Administrators manage the endpoint. The server sends approved data and checks the model's reply. |
| External agent | Bloodhound is the A2A client and sends work to the external agent and looks it up directly. It also provides an MCP server so that an authorized agent can read the evidence of the case. |
| Corgi | The Go client uses a Workspace API key of a trusted Gateway to discover the configured agent by project and published alias. After it checks availability, the card signature and the input contract, it sends the case through A2A 1.0 and saves the messageId. With the task.id, it looks up the task as the original identity and checks the final result. |

[Rudy](../../adr/0007-rudy-for-ai-channels.md) handles communication for all three channels, including protocols, connection limits, card signatures, execution receipts and recovery lookups. `internal/ai` only converts settings, checks the structure of results and maps states. A Corgi result is used only with a valid receipt. Without a task ID, Corgi looks up the original message identifier, and if nothing is found, the case stays open for checking. A Corgi API key only allows calling the agent. Bloodhound still checks read access to the report and evidence itself.

## Running components

| Component | Responsibility |
|---|---|
| [main.go](../../../main.go), [web](../../../web/) | Go embeds static HTML, CSS and JavaScript that use the same-origin HTTP API. At startup it compresses the resources and computes a content hash, and pages load them from paths with the hash. |
| [internal/site](../../../internal/site/) | Site verification, operation catalog, reports and settings, background reviews, task recovery, MCP evidence lookup and optional agent queries of call relations. |
| [adapters](../../../adapters/README.md) | Queries approved versions through the Raggle Python client, and checks CodeGraph, sources and added mappings of the same version. |
| [internal/impact](../../../internal/impact/) | Analyzes hop by hop by change kind, field direction and evidence of use, and keeps combined checks and stopping reasons. |
| [internal/ai](../../../internal/ai/) | Converts settings, checks results and maps states for the [three review channels](../guides/providers.md). Rudy does the communication. |

Each query merges the readable offline contracts and knowledge base operations of the [site settings](../guides/configuration.md). Search uses literal field matches and Raggle results to help with selection. The analysis loads all readable relations again, so that search ranking cannot cut off downstream paths. The Go server needs neither Docker nor an SAP connection.

### Version selection

An operation is identified by its ID and version. A repeated version of a selected operation is refused. Environment and read access are applied first, then a version is chosen for each service.

- The default environment is the first of the project, and the default time is the time of the query. A version applies when its start time ≤ query time < its end time. A version that was not retired has no end. Parallel deployments are kept, and candidate versions that were not chosen are left out.
- For a service with chosen versions, that set replaces selection by time. Other services are still resolved by time. A missing version is listed as a gap and never falls back to another version. A case saves the real time and the versions of each service, including chosen versions that were not found.
- The site creates cases with the time returned by the catalog. A reopened case uses its original pinned versions and checks them again. It never switches to the latest deployment. Deployment gaps keep the record from when the case was created.

### Hop-by-hop tracing

The input is [operations, fields and mappings](../guides/contracts.md). Each change starts separately from the same starting point. Traversal is depth first, in the order of the changes, the first appearance of each consumer and its evidence. Each hop first outputs the full path to that consumer, then extends to later uses.

| Stage | Rule |
|---|---|
| Start | Checks the operation version, direction and field. A new field is traced from its parent operation. For other changes, if the contract does not list the field, a path that needs review is listed first and candidates are still traced. Retired operations are deduplicated by consumer version and call location, and only direct calls are checked. |
| Match | Goes from `from` to `to`, limited to the provider and consumer versions. Direction and field can be `*`. Forwarding and deriving also match subfields of a parent object. For example, `location.city` becomes `address.city` through `location → address`. Different locations in the same consumer are kept. A known consumer without a matching field needs review. If the start has no verifiable consumer, a path that contains only the start needs review. |
| Evidence | Needs a file and either a positive line number or a nonempty symbol. The same service, version and source content share an evidence ID, numbered `e1`, `e2` and so on by first appearance. If evidence is missing or the upstream is uncertain, this hop and all later hops need review. |
| Propagation | `forward` and `derive` continue along the target output, and `request` turns to the target input. Forwarding the whole payload keeps the original field. If a single field has no target, the downstream field is not guessed. Tracing stops at retired operations, UI features, excluded paths and hops that pass nothing on. |
| Termination | Each branch recognizes ancestors by operation, version, direction and field. If expansion meets a cycle or the 16-hop limit, it is also listed as needing review. Global deduplication must not remove branches that merge. Each case has at most 1,000 paths and checks 100,000 edges. Beyond that, it stops and marks a gap. |
| Merging | If at least two different changes in the same consumer operation, version and nonempty `group` have sources and are not excluded, one more path needs review. Each change contributes the last matching chain of the group, joined in the order of the changes. The page numbers each chain again from its own start. |
| Statistics | The three verdicts are counted by path. Only endpoints of affected paths count toward the distinct totals. Non-UI endpoints count services by name and APIs by operation ID, and UI endpoints count UI features by feature ID only. Parallel versions keep their paths, but the same ID is not counted twice. |

#### Verdict precedence

Evidence limits apply first, then the rules below in order. Rules are compared only within the same consumer and version.

1. When an operation is retired, every location that still calls it is affected. For other changes, if a specific use or a whole-payload forward is known, general tolerant parsing does not exclude the field. In this case, general strict parsing is listed beside the specific use only for a new field.
2. When an output field is added and complete evidence shows that unknown fields are rejected, the path is affected with a parsing risk. Under strict parsing, a type or enum change beyond the values accepted for the field is also a risk. The path is excluded only if strict parsing accepts the new value and all other uses are fully ruled out.
3. `ignore` or `tolerant` excludes only in the output direction with `complete:true`. With incomplete evidence, the path needs review.
4. A meaning change without old and new rules, or with identical rules, needs review. The same applies when only a general field use (except whole-payload forwarding), a read or an unknown use is known.
5. A type change beyond what the consumer accepts is affected with a conversion risk. Forwarding, calculation, display, branching, validation or later requests with a specific dependency are affected. Forwarding without a mapping for the field needs review. The risk is recorded separately, and a meaning change can use the risk description in the mapping of the same version.

### Architecture explorer

A read-only page turns the same readable catalog into a call graph. [graph.go](../../../internal/site/graph.go) converts directions and aggregates relations, [explore.js](../../../web/explore.js) manages the catalog, list and details, [graph-model.js](../../../web/graph-model.js) traverses in the browser, and [graph-view.js](../../../web/graph-view.js) draws the 3D graph. When a user expands an operation, [internals.py](../../../adapters/internals.py) first checks read access and `source_users`, then traverses method calls in the CodeGraph of the same version. Optional agent queries traverse the same graph as the bound reader, with rules in [walk.go](../../../internal/site/walk.go) that match the page. For data flow, contracts and component responsibilities, see the [architecture explorer design](architecture-explorer.md). For development status, see the [task list](../../tracking/tasks.md) (Traditional Chinese).

### Web modules

The pages use native ES modules without a build step. `app.js` is the entry of the workbench and `explore.js` of the explorer. Both handle only state and flow.

| Module | Responsibility |
|---|---|
| `shell.js`, `ui.js`, `terms.js` | Shared top bar and sign-in notice, DOM and request helpers, names of verdicts and change kinds |
| `theme.js`, `dogstack.css` | Theme and language state and shared components synced from DogStack. Not changed in this project |
| `dogstack-i18n.js`, `i18n.js`, `locales/` | Language pack runtime synced from DogStack, updating the page in place when the language changes, and the texts and server sentence translations of each language |
| `changes.js`, `picker.js`, `scope.js`, `settings.js` | Change cards, operation and field pickers, time and versions, AI settings |
| `report.js`, `report-result.js`, `paths.js`, `report-text.js` | Submitting and polling, detecting changed content, browsing paths, text summary for pasting |
| `explore-parts.js`, `graph-model.js`, `graph-view.js` | Display parts of the explorer, pure traversal functions, canvas |

### Server sentences

[message.go](../../../internal/message/message.go) defines codes with their Chinese sentences. Each package lists its sentences in its own `messages.go`, and the flow decides by code. The adapter's sentences are in [gaps.py](../../../adapters/gaps.py). A report stores the text together with its code and parameters. When it is checked again, only the text is compared, so old reports without codes still open. For the reasons, see [ADR 0011](../../adr/0011-codes-beside-sentences.md) (Traditional Chinese).

### Storage and access

A single process stores settings and reports in private JSON files per project, and four background workers handle reviews. The running state is saved before sending, and a task ID is saved as soon as it arrives. After a restart, the service only continues queued cases, looks up known tasks or looks up Corgi tasks by the original message identifier. If acceptance cannot be confirmed, the state stays unconfirmed and nothing is sent again.

`sources` contract files stay in memory after parsing. Before each read, the file size, modification time and identity are checked, and a changed file is read again. Access, version selection and evidence comparison are never cached.

Reading a report, sending to AI, writing a review and reading through MCP all check the case identity and pinned versions again. If the new analysis gives paths or cited evidence that differ from the original report, the report is no longer served. Gaps from deployment time queries keep the record of the original case. AI results are checked by the [citation and acceptance rules](../requirements/spec.md#three-ways-to-connect-ai-to-a-change-case).
