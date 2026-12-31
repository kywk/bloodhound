# HTTP API

English | [繁體中文](../../guides/api.md)

[Configuration reference](configuration.md) · [Verdict rules](../architecture/overview.md#hop-by-hop-tracing) · [Agent tools](agents.md)

This is the same-origin API used by the web pages. On a production site, every request needs the [site identity headers](configuration.md#site-identity-headers). Demo mode skips them. Write requests must also come from a page of the same origin. Cross-site requests return 403.

## Paths

| Path | Purpose |
|---|---|
| `GET /api/catalog` | Returns the visible operations, fields and gaps for `environment`, `at` with a time zone, `versions` and `query`. `versions` is URL-encoded JSON. |
| `GET /api/graph` | Returns the call graph of readable operations for the same `environment`, `at` and `versions`, for the architecture explorer. It contains only operations, call directions, basis and source locations, without fields or excerpts. For the format, see the [design](../architecture/architecture-explorer.md#cross-service-graph-contract). |
| `GET /api/graph/internals` | Returns the internal methods of one operation. `service`, `operation`, `version` and `protocol` (`http` or `ui`) are required. `state` is `available`, `restricted` or `unavailable`. Only the `source_users` in the adapter settings can read it. For the format, see the [design](../architecture/architecture-explorer.md#internal-graph-contract). |
| `POST /api/reports` | Send the JSON below. Returns 201, the report ID, the fixed analysis and the AI status. |
| `GET /api/reports/{id}` | Checks the original user, pinned versions and evidence again. If access was removed or cannot be checked, the original report is hidden. |
| `GET /api/settings`, `PUT /api/settings` | Administrators read or fully replace the project settings. Secret values are never returned. |
| `POST /api/settings/test` | Administrators send one provider to test an approved endpoint. It does not run inference or create a task. For the scope, see the [channel guide](providers.md#base-urls-and-keys). |

## Create a case

```json
{
  "environment":"demo",
  "operation":"sap:SD:Z_DEMO_ORDER",
  "version":"2026.12",
  "changes":[{"direction":"output","field":"ORDER.AMOUNT","kind":"semantic_change",
              "before":"excluding tax","after":"including tax","example":"100 becomes 105"}],
  "mode":"off"
}
```

`kind` supports `add`, `remove`, `type_change`, `add_enum_value`, `semantic_change` and `retire` on its own. Without `mode`, the project default is used. You can also send `at` and `versions`, such as `{"billing":["1.4.0","2.0.0"]}`. A case can have up to 64 changes.

The request body is limited to 512 KiB. Writes must use `application/json`. Unknown fields and multiple JSON values are rejected. `field` is limited to 1,024 bytes, and `*` cannot be the changed field. `before`, `after` and `example` are limited to 8,192 bytes each. `after` is required for a type change or a new enum value. Invalid input returns 400, failed site verification returns 401, and access to settings without the administrator role returns 403. The body of an application error is `{"error":"description","code":"code","params":{}}`. `params` appears only when the sentence contains values.

## Response fields

The catalog returns `project`, `user`, `admin`, `demo`, `environment`, `at`, `environments`, `modes`, `defaultMode`, `operations`, `gaps` and `gapCodes`. For operation fields, see the [contract format](contracts.md#file-format). Creating and reopening a report share these fields.

| Field | Format and meaning |
|---|---|
| `id`, `created`, `request` | A 32-digit lowercase hexadecimal ID, an RFC 3339 creation time, and the original request completed with environment, time, pinned versions and review mode. |
| `paths[]` | `status` is `affected`, `excluded` or `unknown`. Contains `reason`, optional `risk`, the array `changes` of change indexes starting at 0, and `hops` including the starting point. `reasonCode`, `reasonParams`, `riskCode` and `riskParams` are optional [sentence codes](#sentence-codes). |
| `paths[].hops[]` | `service`, `operation` (its name), `version`, `field`, `use` (a description) and optional `useCode` and `evidenceId`. |
| `evidence[]`, `gaps[]`, `gapCodes[]` | Evidence has `id`, `service`, `version`, `file` and, where they apply, `line`, `symbol` and `excerpt`. Gaps are an array of strings, and `gapCodes` has the same order. |
| `stats` | `services`, `apis`, `features`, and `affected`, `excluded`, `unknown`. For the counting rules, see [hop-by-hop tracing](../architecture/overview.md#hop-by-hop-tracing). |
| `ai` | `status` and the checked [review fields](providers.md#requests-and-replies). Private work records, credentials and MCP grants are never returned. |

`mode` can be `off`, `llm`, `a2a` or `corgi`. When review is off or there is no evidence, `ai.status` is `off` or `no_evidence`. Poll only for `queued` and `running`. A result becomes `ready` only after its citations are checked. Other states are `failed`, `uncertain`, `canceled`, `invalid`, `restricted` and `rejected`. Restarts and unclear acceptance follow the [lookup rules](providers.md#timeouts-restarts-and-lookups).

## Sentence codes

The Chinese sentences that the server writes also carry stable codes and parameters so that an interface can translate them. The list is in [server-messages.json](../../../tests/server-messages.json), and tests compare it with the code.

- The Chinese fields stay as they were, and callers can ignore the codes. Without a code, with an unknown code or in an old report, show the Chinese text.
- Each item of `gapCodes` is `{"code","params"}`, or `{}` for outside text without a code. If there are no codes at all, the field is left out.
- Parameters contain only values already written in the sentence. A `risk` from a contract file has no code.
- MCP tools and data sent to AI contain no codes.

## Caching and compression

Creating and reading a report returns an `ETag`. During an AI review and when a source is opened, the page can check again with `If-None-Match`. The server first checks current read access and evidence, and answers 304 only if they pass and the content is the same. If access was removed or evidence changed, it answers 404 and the page clears the report. Responses keep `Cache-Control: no-store`, and a proxy must not answer from its own cache.

All `/api/` responses are `no-store`. Requests from the site's own pages (`Sec-Fetch-Site: same-origin`) that accept gzip get compressed responses from 1,400 bytes. The proxy must pass on `Sec-Fetch-Site`, `Accept-Encoding`, `If-None-Match` and the response's `Vary` unchanged, and must not compress `/api/` itself.

Web resources, including the language packs in `locales/`, contain no project data and can be read before sign-in. Browsers can keep scripts, styles and language packs under `/v/<hash>/` for a long time. HTML is checked with an ETag every time, so a new release takes effect at once. If the proxy uses a path allow list, allow `/v/` in addition to `/`, `/explore.html` and `/brand/`.
