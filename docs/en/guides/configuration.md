# Configuration reference

English | [繁體中文](../../guides/configuration.md)

[Deployment steps](deployment.md) · [Contract format](contracts.md) · [Review channels](providers.md) · [Adapter settings](../../../adapters/README.md#site-settings)

## Startup options

| Option | Description |
|---|---|
| `-data` | Required. Private directory for reports and admin settings, created with mode 0700 if it does not exist. Each process uses its own directory. |
| `-site` | Site settings file. Use either this or `-demo`. |
| `-demo` | Uses synthetic data, skips sign-in and turns off external review. Run it in a directory that contains `fixtures/`, on your own machine only. |
| `-listen` | Defaults to `127.0.0.1:8765`. Accepts only loopback IPs. |

## Site settings file

See [site.example.json](../../examples/site.example.json) for a full example and the [deployment steps](deployment.md#3-fill-in-settings-and-secrets) for a minimal one. For secrets, give only the environment variable name. Never write the secret in the file.

| Field | Required | Description |
|---|---|---|
| `proxyKeyEnv` | Yes | Environment variable that holds the proxy secret. The service does not start if the variable is empty. |
| `projects[]` | Yes | At least one project. |

Fields of each project:

| Field | Required | Description |
|---|---|---|
| `id` | Yes | 1 to 64 letters, digits, `_` or `-`, starting with a letter or digit. Must be unique. |
| `readers` | Yes | Maps user identifiers to roles. A `reader` can create cases and read their own reports. An `admin` can also set up and test AI but cannot read other people's reports. |
| `environments` | Yes | Deployment environment names. The first is the default. |
| `sources` | One of the two | Array of [contract file](contracts.md) paths. All readers of the project can see the content, and excerpts may be sent to the AI you turn on. |
| `adapter` | One of the two | Array with the fixed command and arguments of the [adapter](../../../adapters/README.md#site-settings). Can be used together with `sources`. |
| `destinations` | No | Allowed AI destinations. The admin page can only use combinations listed here. |
| `settings` | No | Initial `defaultMode` and `providers`, in the format of [review channels](providers.md#base-urls-and-keys). Once saved in the admin page, the admin settings are used instead. |
| `mcpKeyEnv` | No | Secret variable for [evidence lookup by external agents](agents.md#external-agents-look-up-evidence). Must differ from `proxyKeyEnv`. |
| `explorer` | No | `keyEnv` and the bound reader `user` for [agent queries](agents.md#agents-query-call-relations). The secret variable must not be shared with any other use. |

Fields of `destinations[]`:

| Field | Description |
|---|---|
| `mode` | `llm`, `a2a` or `corgi`. |
| `url` | Full base URL. Must match the one in the admin page. The trailing slash is optional. |
| `keyEnv` | Environment variable that holds the outbound secret. Can be left out for models or external agents that need no authentication. |
| `project`, `alias` | Corgi only. `project` is the canonical ID, not a slug. |
| `private` | Set to `true` to approve an internal HTTPS address. For the allowed ranges, see the [channel guide](providers.md#base-urls-and-keys). |

## Site identity headers

After the proxy verifies the user, it sets these headers on every request and overwrites any headers with the same names from outside.

| Header | Value |
|---|---|
| `Authorization` | `Bearer`, a space and the proxy secret |
| `X-Bloodhound-Project` | `projects[].id`, such as `demo` |
| `X-Bloodhound-User` | A user identifier in `readers`, such as `analyst` |

## Environment variables

The service reads the variables named in the settings file. The adapter inherits the service's full environment.

| Variable (sample name) | Purpose |
|---|---|
| `BH_PROXY_TOKEN` | `proxyKeyEnv` |
| `BH_MCP_TOKEN` | `mcpKeyEnv` |
| `BH_EXPLORER_TOKEN` | `explorer.keyEnv` |
| `BH_MODEL_KEY`, `BH_AGENT_KEY`, `BH_WORKSPACE_KEY` | `destinations[].keyEnv` |
| `DEMO_READER_DSN` | Database connection named by the adapter's `dsn_env` |
| `RAGGLE_EMBED_*` | Vector settings when the adapter uses hybrid search |

`BH_RELEASE_ROOT`, `BH_ACTIVATE` and `BH_PROBE_CONFIG` are for deployment and are used only by the [release script](deployment.md#5-release-the-program). For the CI variables of analyzed services, see [service indexes](../../examples/ci/README.md#gitlab-ci-and-deployment-records).

## When changes take effect

| Change | Takes effect |
|---|---|
| `site.json` | On the next request. A format error makes the whole site return 401, so test-start with the same file before you replace it. |
| Contract files | On the next request. |
| Adapter settings | On the next query. |
| AI settings in the admin page | As soon as they are saved. Unfinished cases that use the old settings become `restricted`. |
| Environment variables and secrets | After the service restarts. |

Admin settings are stored in `<data directory>/<project>/settings.json` and take precedence over `settings` in `site.json`. They are still checked against `destinations` on every use.

## Fixed limits

These values are in the code and cannot be configured.

| Item | Limit |
|---|---|
| Request body | 512 KiB |
| Changes per case | 64 |
| Paths and relation checks per case | 1,000 paths and 100,000 checks. Beyond that, the analysis stops and lists a gap |
| Each path | 16 hops |
| One adapter query | 45 seconds |
| AI reviews at the same time | 4, with up to 128 more queued. Cases that do not fit in the queue become `failed` |
| One AI review | 60 seconds by default, adjustable up to 3,600 seconds in the channel settings |
| Wait when the service stops | 10 seconds |
