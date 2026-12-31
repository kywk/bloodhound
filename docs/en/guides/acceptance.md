# Site acceptance checklist

English | [繁體中文](../../guides/acceptance.md)

[Deployment](deployment.md) · [Site settings](configuration.md) · [Review channels](providers.md) · [Adapter](../../../adapters/README.md)

After you deploy to a test environment, check the sections in order. Do not continue until the previous section passes. Keep results and screenshots in private space on the deployment side. Public records say only whether a check passed. Prepare two reader accounts, A and B, where B cannot read one service that A can, and an administrator account.

## 1. Deployment and sign-in

| Check | Passes when |
|---|---|
| Package | The executable's version matches the approved Git SHA, and `ci/release.py verify` passes. |
| Direct connection | Other hosts cannot reach the service port. Only the site proxy can. |
| Not signed in | Opening `/api/catalog` returns 401 or redirects to sign-in. |
| Web resources | Open the home page through the proxy. Scripts under `/v/` return 200 with `immutable`, and `/api/` responses have `no-store`. |
| Forged headers | When a browser sends its own `X-Bloodhound-User`, the query still uses the person who is really signed in. |
| Roles | A reader gets 403 for the settings, and an administrator can open them. |
| Restart | After the service restarts, earlier reports still open. |

## 2. Data and access

| Check | Passes when |
|---|---|
| Catalog | For three sampled services, operations, fields and deployed versions match the source. Services without an index are listed as gaps. |
| Read access | B cannot see A's extra service in the workbench or the architecture explorer. |
| Shared links | When B opens an explorer link copied by A, content only A can read does not appear. B cannot open A's report. |
| Removed access | After A's audience is removed in Raggle, new queries and reopened reports no longer show the content. Restore it after the check. |
| Query time | Record the first catalog load time and the number of snapshots. One adapter query is limited to 45 seconds. |

## 3. Impact analysis and architecture explorer

Choose a real call chain whose answer you know, ideally with an SAP function, a backend and a frontend.

| Check | Passes when |
|---|---|
| Report filters | Search first, then select a nonzero verdict number with the keyboard. The search is cleared, focus moves to the matching filter, and the number of paths matches the summary. |
| Summary and reuse | The copied summary contains no code excerpts. After you reopen an old report and select **Reuse case**, submitting it unchanged gives the same statistics. |
| Hop results | Compare each one with the maintainer's answer, and record misses, false alarms and paths that need review separately. |
| Evidence | Sampled files and line numbers match the source of that version. |
| Call direction | Callers are on the left and callees on the right. The graph and the list have the same number of nodes. |
| Internal methods | Sample ten APIs and record how many can be expanded. It is normal that operations with only OpenAPI evidence are unavailable. |
| Internal read access | An account outside `source_users` sees only the restricted notice and no method names. |
| Devices | On a phone, you can search, change the start and view sources. |

## 4. AI review (when turned on)

Start with synthetic cases only. Accept each channel separately, and skip channels you do not use.

| Check | Passes when |
|---|---|
| Connection test | Each channel passes, and the other side produced no inference or task. External agents without a card are an exception, see the [channel guide](providers.md#base-urls-and-keys). |
| Review | The status is complete, the cited evidence belongs to the case, and there are verification steps. |
| Failure | With a wrong model or a disabled agent, the original report is still readable and shows the failed status. |
| Restart | Restart the service during a review. External agents and Corgi do not receive the request twice. |
| Cost | The number of calls on the other side matches the number of cases. |

## 5. Agent queries (when turned on)

| Check | Passes when |
|---|---|
| Credentials | Only the query key works for `/mcp/{project}/explore`. The case MCP key gets 401. |
| Scope | The agent cannot find services that the bound reader cannot see. |
| Results | With the same start, direction, depth and time, the numbers of nodes and relations match the page. |
| Turning off | After the bound reader is removed, the endpoint returns 401 and the site still works. |

## 6. Rollback

Follow [failure and rollback](deployment.md#failure-and-rollback) to switch to the previous version. Confirm that sign-in and existing reports work, then switch back to the new version. For a first deployment without a previous version, skip this and note that it was not rehearsed.
