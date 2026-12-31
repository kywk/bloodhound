# Operations manual

English | [繁體中文](../../guides/operations.md)

[Deployment](deployment.md) · [Configuration reference](configuration.md) · [Site acceptance](acceptance.md)

Paths follow the layout in the [deployment guide](deployment.md#2-prepare-the-host).

## Routine checks

| Check | How | Act when |
|---|---|---|
| Service available | [Launch check in the deployment guide](deployment.md#6-confirm-the-launch) | It is not 200 or times out |
| Data complete | Read `gaps` from `/api/catalog` | New gaps appear. A healthy service can also have gaps |
| Query time | Response time in the proxy log | It nears 45 seconds, when the adapter times out |
| Review results | `ai.status` of reports | `failed`, `uncertain` or `restricted` increase |
| Disk | Usage of `/var/lib/bloodhound` | Reports are never removed automatically |

The service writes a log only when it starts, fails to stop or cannot save a review state. Use `journalctl -u bloodhound.service` to read it. It does not record requests, users or operation names, so keep access records in the proxy. URLs in the proxy log can contain operation identifiers. Limit who can read them under your site's rules.

## Back up and restore

Back up `/etc/bloodhound` and `/var/lib/bloodhound`. Both contain sensitive data, so encrypt backups and limit who can read them. Reports are written by renaming, so you can copy them while the service runs.

To restore, in order:

1. Stop the service and save the current state.
2. Restore the settings and data directories, and check owners and permissions.
3. Restore the contract files and the Raggle database to a compatible version. A report whose original version is missing returns 404.
4. Start the service and open several reports as the people who created them.

If the restored backup contains cases under review, the service looks up the original tasks after it starts and does not send them again. `queued` cases are sent. If they had in fact finished, they may be billed twice, so take stock first.

## Clean up old reports

The site decides how long to keep reports. List reports not updated for 180 days first, and delete them after checking. After deletion, the original link returns 404 and the report cannot be recovered.

```sh
find /var/lib/bloodhound -path '*/reports/*.json' -mtime +180 -print
```

## Change user access

Edit `readers` in `site.json`. The change takes effect on the next request. Run this as root, and make a copy first. `-p` keeps the group and permissions. Without it, the service cannot read the new file and the whole site returns 401.

```sh
cp -p /etc/bloodhound/site.json /etc/bloodhound/site.new.json
```

Edit `site.new.json`, test-start with it and rename it over the original only if that works.

```sh
set -eu
new=/etc/bloodhound/site.new.json
data=$(mktemp -d)
set -a; . /etc/bloodhound/runtime.env; set +a
timeout 3 /opt/bloodhound/current/bloodhound -listen 127.0.0.1:0 -site "$new" -data "$data" || test $? = 124
rm -r "$data"
mv "$new" /etc/bloodhound/site.json
```

If a setting is wrong, the program exits at once with the reason, and the original settings are not affected. Removed users can no longer open their own reports, and queries by agents bound to them stop too.

## Replace secrets

| Secret | Steps |
|---|---|
| Proxy secret | Update `runtime.env`, the proxy's identity settings and `probe.curl` together, restart the service, then reload the proxy. Requests between the two steps get 401. |
| Agent secret | Update `runtime.env`, restart the service, then tell the agent's maintainer. |
| Outbound AI secret | First [list the cases under review](#list-cases-under-review). Once there are none, update and restart, then have an administrator test the connection. |
| Database connection | Update `runtime.env`, restart, and confirm that the catalog has no new gaps. |

## List cases under review

Run this as the service account. The output contains only the project, report ID, channel, status and whether there is a task ID.

```sh
python3 - /var/lib/bloodhound <<'PY'
import json, pathlib, sys
for path in sorted(pathlib.Path(sys.argv[1]).glob("*/reports/*.json")):
    r = json.loads(path.read_text())
    state = r["Report"]["ai"]["status"]
    if state in ("queued", "running", "uncertain"):
        print(r["Project"], r["Report"]["id"], r["Provider"]["mode"], state, "task" if r["Task"] else "no-task")
PY
```

## Troubleshooting

| Symptom | Cause and action |
|---|---|
| Startup fails: `請綁定本機迴路 IP` (bind to a local loopback IP) | `-listen` accepts only loopback addresses. The proxy serves outside traffic. |
| Startup fails: `missing projects or proxy key` | There are no projects, or the variable named by `proxyKeyEnv` is empty. |
| Startup fails: `invalid project configuration` | A project ID is repeated or malformed, readers, environments or data sources are missing, or `mcpKeyEnv` shares a variable with the proxy secret. |
| Startup fails: `explorer needs its own key` | `explorer.keyEnv` shares a variable with another use. |
| The whole site suddenly returns 401 | `site.json` is malformed, the service account cannot read it, or the proxy secrets differ. Check file permissions first, then check the content with a test start. |
| One user gets 401 | The user is not in the project's `readers`, or the proxy sends a different identifier, such as another letter case or a domain suffix. |
| Writes return 403 | The proxy changed `Host` or `Sec-Fetch-Site`. The settings page also returns 403 when the user is not an administrator. |
| Blank page, scripts return 404 | The proxy does not allow `/v/`. |
| `/mcp/` returns `invalid Host header` | The proxy must change `Host` to `127.0.0.1:8765`. |
| "The knowledge base could not be queried, or access has expired" | The adapter failed or took longer than 45 seconds. Run the same command as the service account, and check the Python environment, database connection and role. |
| "Could not load the project’s contracts and mappings" | A contract file does not exist, cannot be read or has invalid JSON. |
| "An operation version is duplicated" | Two sources provide the same operation and version. SAP and Raggle should use different service names. |
| An old report returns 404 | The user lost read access, or the [contract](contracts.md#update-a-contract-file) or index differs from when the case was created. |
| The catalog shows "AI settings are unavailable right now" | A destination in the admin settings was removed from `destinations`. Add the approved item back, or move `<project>/settings.json` away to use the site defaults. |
| A review stays at `uncertain` | It cannot be confirmed whether the other side accepted it, and it is not sent again automatically. Reconcile with them by report ID. |

For all AI states, see the [channel guide](providers.md#timeouts-restarts-and-lookups).

## Upgrade steps for specific versions

### Upgrade to the Rudy version

Review channels now use Rudy. The settings and report formats are the same, so nothing needs converting. Before you upgrade, list the work in progress. Otherwise, changed settings turn unfinished cases into `restricted`.

1. **Build environment.** Upgrade to Go 1.26 or later, and confirm that the build host can get the Rudy version in `go.mod`.
2. **Stop new cases.** Temporarily refuse `POST /api/reports` at the site proxy. Keep the old version running and reports readable.
3. **Take stock.** Follow the [listing steps](#list-cases-under-review) to find work in progress.
4. **Wait until it is empty.** Repeat until there are no `queued` or `running` cases. `uncertain` is not checked again automatically. Use the report ID as the message identifier and reconcile with the source by hand.
5. **Stop the old version and back up.** Copy the site settings and the data directory.
6. **Correct the Corgi project.** In `destinations`, `settings.providers` and `<project>/settings.json` in the data directory, change slugs to the same canonical ID.
   Also check the URL of each channel. A host name with an underscore (`_`) must be renamed first. The new version does not accept it, and the project's settings could not be read.
7. **Start the new version.** Switch over with the [deployment steps](deployment.md#5-release-the-program). An administrator tests each connection, checks reviews with a synthetic case, and then accepts new cases again. Corgi agents must provide execution receipts.

If you cannot wait until it is empty, do not change the channel settings that those cases use. After it starts, the new version handles them as follows. Work that has started is never sent again.

| State when stopped | What the new version does |
|---|---|
| `queued` | It was not sent. Checks access again and sends it once. Corgi fails before sending if a slug is still used. |
| `running` with a task ID | Looks up the task at the target in the original settings. If the settings changed or access was removed, it becomes `restricted`. |
| `running` without a task ID, Corgi | Looks it up by the original message identifier. If nothing is found, it becomes `uncertain`. |
| `running` without a task ID, other channels | Becomes `uncertain`, and a person reconciles it. |

To roll back, first stop new cases and clear the work in progress of the new version, then switch back to the old package. Canonical IDs also work in the old version.
