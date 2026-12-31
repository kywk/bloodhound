# Bloodhound specification

English | [繁體中文](../../requirements/spec.md)

Operations engineers need answers to two questions. **Impact analysis** determines which services, APIs and UI features a field change affects, for notification and verification. The **architecture explorer** shows who calls whom and helps choose a starting point. Both use the same authorized, versioned catalog. Only the first creates reports.

[Architecture and verdict rules](../architecture/overview.md) · [Technology choices](../../../.agent-rules/tech-stack.md) (Traditional Chinese) · [Site and API contract](../guides/api.md) · [Glossary](../GLOSSARY.md)

Current Go reports must reopen at their original link and be checked again. [ADR 0001](../../adr/0001-go-server.md) (Traditional Chinese) waives only the migration of the retired Python v2.

## Input and output of an investigation

1. **Set the scope.** Choose an environment in the workbench. By default, the versions really deployed now are used. You can choose a past time or versions per service. Parallel versions and gaps for versions that were not found are kept. Search only helps you choose a starting point. The analysis needs all readable relations.
2. **Create a case.** Each case has one versioned HTTP operation (service, method, route) or SAP RFC (system, module, function). Choose fields from the contract or type a path. A case has 1 to 64 changes, each with a direction, kind, old and new rule and an optional example. Adding, removing, type changes, new enum values and meaning changes are supported. Retiring a whole operation must be submitted alone and needs no direction or field. A UI feature can only be an endpoint of the impact.
3. **Judge hop by hop.** Trace from the provider to consumers. Each hop lists the version, field, use and available evidence, and keeps separate branches and stopping reasons. A known mapping is followed even when no conclusion is possible. Combined uses of several fields are listed separately by the [verdict and counting rules](../architecture/overview.md#hop-by-hop-tracing).
4. **Read the report.** Each path has exactly one verdict. **Affected** must name the dependent behavior. Forwarding can change output, and a runtime exception needs its own evidence. **Excluded** needs parsing, use and propagation to be fully checked. **Needs review** keeps paths with missing evidence, dynamic behavior or uncertainty. A known call alone does not count as affected. Gaps are listed separately, and missing data must not be read as no impact.
5. **Save and reopen.** The fixed analysis is saved first, then the chosen channel reviews it in the background. AI can compare old and new rules, cite evidence of the case and suggest checks. It does not change the original verdicts. If review is off, has no evidence or fails, the original analysis is still readable, as long as the original user has access and the evidence can be checked again. Every new run creates a new report.

## Workbench

`/` is available in Traditional Chinese and English, with Traditional Chinese as the default. It offers a system, light or dark theme and [brand brown for the main action](../../../DESIGN.md#品牌與色彩) (Traditional Chinese). On the desktop, the change case is edited on the left. The right side first shows instructions. After the analysis it shows the report summary, distinct counts and gaps, with tabs for impact paths, AI review and changes. Verdicts use text and icons, and red, amber and green tell apart affected, needs review and excluded. Up to 900 px, there is a single column. After submitting, focus moves to the report, and you can go back to the form.

Demo mode runs on its own with [synthetic data](../../../fixtures/go-demo/) and a prefilled amount case. One click applies "make the amount include tax", "change the currency too" or "add a discount reason". To start it, see the [README](../../../README.md#quick-start).

- The catalog can be searched by operation, service, version or field and filtered by protocol and SAP module. Choosing another operation resets the changes, and choosing the same operation and version again keeps the input. After an edit, the report is marked as a previous report so that old and new conditions are not confused.
- Operations, contract fields and paths show 20 per page. Paths can be searched across pages by service, operation, field or version, and filtered by the three verdicts, by risk and by multiple fields. The last two can overlap and are not added to the verdict totals. When nothing matches, the filters can be cleared.
- The first path with a risk is expanded first, or the first path if there is no risk. Paths can be expanded one by one or for the whole page. Opening a source checks read access again. If only the AI progress changes, search, page and expanded state stay. If access is removed or evidence does not match, the whole report is cleared.
- Only the creator can open the report link. To notify others, use **Copy summary**. The summary is plain text with the case, changes, statistics, affected endpoints and endpoints that need review, risks and data gaps, in that order. The same endpoint is merged into one item with all its reasons. If something needs review or there are gaps, it ends with a reminder that this does not mean there is no impact. The summary contains no code excerpts, file locations or AI review.
- **Reuse case** loads the environment, time, versions and all changes saved in the report into the form. The operation must be in the catalog that is readable now. Otherwise another operation is selected with a notice. Submitting it unchanged gives the same statistics.

## Architecture explorer

`/explore.html` is a separate read-only page. Enter an operation from the service overview, or search for HTTP, SAP RFC and UI features. The call graph points from caller to callee, opposite to the direction of field impact. It offers a desktop 3D graph, an equivalent list, internal methods for those with access, and creating a case with an operation of the same version. Shared links are queried with the read access of the person who opens them. For details, see the [explorer specification and cases O to Z](architecture-explorer.md) and the [graph design](../architecture/architecture-explorer.md).

## Behavior to keep in a rebuild

The [design](../../../DESIGN.md) (Traditional Chinese) defines layout, order of actions and breakpoints. The [site contract](../guides/api.md) defines request and response fields. The [hop rules](../architecture/overview.md#hop-by-hop-tracing) define verdict order, stopping conditions, merging and statistics. All three are accepted with the same cases below.

| State or action | Expected result |
|---|---|
| First load | Gets the catalog or call graph first. 401 shows the site sign-in notice with a retry and never accepts a password. Without an operation to choose, analysis is disabled and the scope can be adjusted. |
| Set the scope | Versions chosen for a service come first, and other services follow the time. Parallel versions are kept, and missing ones are listed as gaps. Workbench search uses the catalog time, and the analysis queries all relations again for the same time. |
| Submit | Editing is locked and progress is shown. Type changes and new enum values require the new value. On success the report opens at `/?report=<id>`. On failure the input is kept, the original status text returns and the reason is shown. |
| Read | Case statistics do not change with the search. Selecting a nonzero verdict number clears the search, selects the verdict and focuses the filter button. Switching filters directly keeps the search. Clearing the filters goes back to the first page of all paths and the search box. The expanded state of each path is kept. |
| Update | Only queued and running AI is polled. Unchanged content returns 304, and temporary failures show a notice and retry. Opening a source checks access first. When access is lost or evidence is invalid, the source closes at once and the report content is removed. |
| Share | A report is limited to its creator, and reopening it shows the saved input and review. Explorer links are queried with the access of the person who opens them. If the start cannot be found, a notice appears and the page returns to the overview. |

### Performance and transfer

These are acceptance thresholds in a synthetic environment. For the measurement conditions, see the [record](../../tracking/devlog/overhaul.md) (Traditional Chinese).

| Item | Requirement |
|---|---|
| Large data | With 5,000 operations and 1,000 paths of eight hops, menus and paths create only 20 rows per page. Filters and search still cover everything. |
| Call graph | With 300 nodes and 1,000 relations, the first frame takes less than 200 ms and redrawing while dragging less than 16.7 ms. |
| Web resources | The first load is at most 60 KB. Later visits without a new release do not download scripts and styles again. After a release, the whole new set is used at once. |
| Offline contracts | An unchanged file is not parsed again, and a changed file takes effect on the next request. Access and evidence are checked every time. |

## Synthetic acceptance baseline

Use the [demo catalog](../../../fixtures/go-demo/catalog.json) with the environment `demo`, AI off and no version overrides, unless a case says otherwise. The first four rows each create a case, and the last only queries the graph. Numbers are affected / excluded / needs review, in that order. Reasons and sources must also be checked one by one.

| Input | Expected result |
|---|---|
| Output `ORDER.AMOUNT` of `Z_DEMO_ORDER@2026.12` changes from excluding tax to including it | 4 / 1 / 2. Two services, two APIs and two UI features. `orders` renames it to `amount`, and `billing@1.4.0` derives `total` with a risk of charging tax twice, traced to the checkout screen. `status` is excluded, and `audit` and `receipts` need review. |
| The amount includes tax, and `ORDER.CURRENCY` changes from USD to TWD | 8 / 2 / 7. Of the 17 paths, 3 are combined uses, and there are still 2 UI features. |
| Only the amount changes, with `{"billing":["2.0.0"]}` | 4 / 1 / 2. The new version only forwards the value and no longer warns about charging tax twice. The first case, reopened, still shows the risk of the old version. |
| The output of `GET /orders/{id}@2.1.0` in `orders` adds `discountReason` | 1 / 1 / 3. `receipts` rejects unknown fields, `status` is excluded and the rest need review. |
| Explore the same order API, both directions, depth 3 | 8 nodes and 7 relations. With internals expanded, 14 nodes and 14 relations, reaching the RFC through `OrderClient::fetch`. |

## Acceptance scenarios

[Java cases A to E](../../../fixtures/bh-01/README.md) are an independent behavior check. For acceptance, label the expected paths by hand on the same snapshots, and record misses, false alarms and paths that need review for each path.

| Case | Stimulus | Expected observable result |
|---|---|---|
| A Two consumers | The catalog service removes location from its response. The summary service renames it to region, and the search service builds a filter parameter from it. | Both consumers are listed with their uses and sources, without a call edge between them. |
| B Excluded or needs review | One more consumer projects only title, and its parser allows a missing location. Another reads the field with a key chosen at run time. | The first is excluded with evidence, and the second needs review. |
| C Several hops | The entry service reads region from the summary service and also receives the full response through another path. | The report follows both the rename and the whole-payload forward and keeps two paths with different sources. With a callback that forms a cycle, the query still finishes. |
| D Parsing failure | A new enum value is added. The synthetic SDK uses a strict parser that throws on this value, even if later code does not read the field. | The report names the parsing location and a failing input that can be replayed. |
| E Gaps and versions | An old version of the same operation reads the field, and the new version no longer does. An SDK that cannot be parsed, an unindexed snapshot and an unavailable model are also provided. | Results change with the version, coverage gaps are visible, and the fixed analysis can be read while the model is unavailable. |
| I New field | The response adds a discount reason. Neither of two consumers reads it explicitly. The first rejects unknown fields, and the second allows them and reads only the title. | The new field can be submitted. The first lists the condition for rejection and the parsing evidence, and the second is excluded with complete evidence. If the parsing evidence is removed, the second must need review instead. |
| J Across protocols | An order RFC of a synthetic SAP module changes the amount from excluding tax to including it. Service A renames and forwards it, service B adds tax again, and a details screen shows the result. | Lists the forwarding in A, the risk of charging tax twice in B and the use on screen. Even when only the field mapping is known, later candidates are kept and tracing does not stop at A. |
| K Several fields | The unit of an amount and its currency change together. The screen decides by currency whether to convert the amount, and both fields reach the same feature by different paths. | Lists the two source paths separately and names the shared condition and what is missing. The feature is counted once. The AI review can cite the rules and uses of both fields. |
| L Version consistency | Frontend and backend each have indexes of two versions, and one version lacks its CodeGraph. | The report names the gap and does not fill it with the index of another version. Every confirmed use can be traced to the source of its version. |

## Three ways to connect AI to a change case

The [channel contract](../guides/providers.md) defines connection, sending and lookup. A review is used only if it has distinct valid evidence IDs of the case, a nonempty explanation and 1 to 5 nonempty verification steps.

1. **Direct LLM.** An administrator sets the endpoint, model, key reference and timeout of an OpenAI-compatible Chat Completions service in the admin page and tests the connection. The server reads the key. For all three methods, the connection test runs no inference and creates no task.
2. **External agent.** Bloodhound sends the review work to an external agent through A2A and gets the result from the returned message or task. The external agent can use separate credentials to look up approved cases and evidence with Bloodhound's MCP tools.
3. **Corgi agent.** Configure and publish an agent in Corgi. Bloodhound finds the target by the approved project and alias, sends the work through Corgi and checks the task state, execution receipt and result. If the receipt is missing or invalid, the result is not used and nothing is sent again. The first two methods work without it.

Administrators set the channels and the default of a project, and users can choose another or turn review off when they create a case. A failed connection never switches to another channel automatically.

A report can be read only by its creator in the same project. Administrators cannot read it for them either. Identity, pinned versions and evidence are checked again when sending, looking up evidence, writing results and reopening. The original channel, execution state and failure reason are saved. When acceptance is unclear, nothing is sent again.

| Case | Input and situation | Acceptance condition |
|---|---|---|
| F | The user leaves the page, the server restarts, the reply to sending is lost | The original URL still shows the fixed analysis, known tasks are looked up further, and the state is stated when acceptance cannot be confirmed. |
| G | A request across tenants, snapshot access removed, work of an old version arrives late | Another tenant cannot get tasks or private paths. When access needed by a report is removed, the whole case is unreadable. An old review belongs only to its original version. |
| H | The endpoint fails, or the agent rejects the work or returns a wrong evidence ID | The original report and the AI state are shown, and an invalid review cannot be used as a verdict. |
| M | The same synthetic input is used with all three methods | Each produces its own review that cites evidence of that run. The test environments for the direct model and the external agent have no Corgi. |
| N | CI adds knowledge itself while neither Bloodhound nor Corgi runs | CI can build both indexes, and added knowledge can be checked against its source. CI needs no credentials for case reviews. |

## CI/CD of frontend and backend services

The project provides [GitLab CI and standalone script examples](../../examples/ci/README.md). They support Nuxt/Vue (JS, TS) and Spring Java (OpenAPI). Other frameworks use the same service and version handoff format. Each service builds a CodeGraph and a Raggle v3 snapshot for RAG from the same version, stored centrally in private space on the deployment side. Locatable sources, extraction gaps and the state of each index are kept.

A merge request verifies the preview artifacts, and the protected main branch publishes the official knowledge. After a real deployment succeeds, CD separately records the time in effect, environment, instance and version. If building an index or vectors fails, the usable data of the same version is kept, the gap is marked and the step can be retried alone. It must not block the business deployment or borrow evidence from another version.

A service's CI can call an LLM gateway itself to create proposals for review, with its own credentials and without depending on Bloodhound's admin page or Corgi.

- The frontend records features, pages and the APIs they call. Evidence of field use must tell apart display, conditions, calculation and later requests. If only a call from a page to an API is known, the page is a candidate and the field use needs review.
- The backend records its public HTTP operations, the upstream HTTP operations or SAP RFC functions it calls, field mappings, and parsing and validation rules. For RFCs, input, output, changing and table parameters are traced, including renames, derived values, whole-payload forwarding and the sources of later requests. The deployment side can add private mappings for dynamic calls and keeps their source and unconfirmed parts.
- The deployment side imports SAP contracts by version and keeps the system, module, function, parameters and structures. Users can describe what is missing, and the report must tell their descriptions apart from imported contracts. The analysis works without a connection to SAP.

## Release and retry acceptance

- For an analyzed service, a merge request only builds and verifies by default. It imports only with a restricted preview space and database identity. Official knowledge and AI proposals run separately. Different services, different versions and unreviewed mappings must not be mixed.
- Rebuilds of the same version keep separate job directories. The selection record is updated only after an import or release succeeds. Failed vectors can be computed alone. Sending the same deployment event again must not count twice, and changing the version of an original event is refused.
- Bloodhound's own [release flow](../../../ci/README.md) verifies the service, site, documents and package integrity. Only the protected main branch has a manual deployment entry. If a start fails and there is a known old version, recovery should be attempted.
