# Deployment guide

English | [繁體中文](../../guides/deployment.md)

[Configuration reference](configuration.md) · [Site acceptance](acceptance.md) · [Operations](operations.md) · [Packaging and pipeline](../../../ci/README.md)

This guide deploys Bloodhound on one Linux host, with a reverse proxy for TLS and sign-in. Complete the steps in order and release with the [site acceptance checklist](acceptance.md). If you only want to try it, use the [synthetic case in the README](../../../README.md#quick-start).

```mermaid
flowchart LR
    B["Browser"] -->|HTTPS| P["Reverse proxy"]
    A["Agent (optional)"] -->|"HTTPS /mcp/"| P
    P -->|checks sign-in| L["Site sign-in service"]
    P -->|"127.0.0.1:8765 with identity headers"| S["Bloodhound"]
    S --> D["Private report directory"]
    S --> C["SAP contract files"]
    S -->|started once per query| K["Raggle adapter"]
    K --> G["PostgreSQL and indexes"]
    S -.->|optional| M["AI review destination"]
```

## 1. Check the prerequisites

| Item | Requirement |
|---|---|
| Host | Linux with systemd, with the same operating system and CPU architecture as the build host. The program needs neither Go nor Node.js. |
| Reverse proxy | On the same host as Bloodhound or in the same network namespace. The program listens only on a loopback address and refuses to start with any other. |
| Sign-in service | Can check the sign-in state for the proxy and return a user identifier. Bloodhound does not handle passwords. |
| Data sources | At least one of SAP contract files and the Raggle adapter. Raggle also needs Python 3.12 or later and the [adapter dependencies](../../../adapters/README.md). |
| Package | Produced by the [project pipeline](../../../ci/README.md), with a known full Git SHA. |

## 2. Prepare the host

These paths match the [service example](../../examples/bloodhound.service).

| Path | Content | Owner and mode |
|---|---|---|
| `/opt/bloodhound` | Program versions and the `current` link | Writable by the deploy account, read-only for the service account |
| `/etc/bloodhound/site.json` | [Site settings](configuration.md#site-settings-file) | `root:bloodhound`, 0640 |
| `/etc/bloodhound/runtime.env` | Secrets | `root:root`, 0600, read by systemd |
| `/etc/bloodhound/probe.curl` | Identity headers for the startup check | Deploy account, 0600 |
| `/var/lib/bloodhound` | Reports and admin settings | Service account, 0700, created by systemd |

Run this as root. Replace `deploy` with the account that runs deployment jobs.

```sh
useradd --system --home-dir /var/lib/bloodhound --shell /usr/sbin/nologin bloodhound
install -d -o deploy -g deploy -m 0755 /opt/bloodhound
install -d -o root -g bloodhound -m 0751 /etc/bloodhound
install -o root -g bloodhound -m 0640 docs/examples/site.example.json /etc/bloodhound/site.json
install -o root -g root -m 0600 /dev/null /etc/bloodhound/runtime.env
install -o deploy -g deploy -m 0600 /dev/null /etc/bloodhound/probe.curl
install -o root -g root -m 0644 docs/examples/bloodhound.service /etc/systemd/system/bloodhound.service
install -o root -g root -m 0755 ci/activate-systemd.sh /usr/local/sbin/bloodhound-activate
systemctl daemon-reload
systemctl enable bloodhound.service
```

The service has no program yet, so do not start it. Also let the deploy account restart `bloodhound.service`, for example with a polkit rule, limited to this unit.

## 3. Fill in settings and secrets

1. Edit `/etc/bloodhound/site.json`. For the first launch, keep only one project and remove `mcpKeyEnv`, `explorer` and `destinations` from the template. Turn them on one by one after the basic features work.

   ```json
   {
     "proxyKeyEnv": "BH_PROXY_TOKEN",
     "projects": [{
       "id": "demo",
       "readers": {"analyst": "reader", "operator": "admin"},
       "environments": ["production"],
       "sources": ["/etc/bloodhound/contracts/erp.json"]
     }]
   }
   ```

2. Generate a proxy secret and write it to `/etc/bloodhound/runtime.env` as `BH_PROXY_TOKEN=value`. You can generate one with `openssl rand -hex 32`. You will enter the same value in the proxy later.
3. Put contract files in `/etc/bloodhound/contracts/`, readable by the service account. Always use absolute paths, because relative paths change when `current` switches versions. For the format, see [contracts and mappings](contracts.md).
4. With Raggle, prepare `knowledge.json` as described in the [adapter guide](../../../adapters/README.md#site-settings) and add `adapter` to the project. In the package, the adapter is at `/opt/bloodhound/current/adapters/knowledge.py`. The database connection string also goes in `runtime.env`.
5. Put three identity header lines in `/etc/bloodhound/probe.curl`. Use a low-privilege reader that exists only for this check. The file contains a secret, so do not print it or turn on shell tracing.

   ```text
   header = "Authorization: Bearer PROXY_SECRET"
   header = "X-Bloodhound-Project: demo"
   header = "X-Bloodhound-User: analyst"
   ```

## 4. Set up the reverse proxy

Start from [nginx.conf](../../examples/nginx.conf) and [nginx-identity.conf](../../examples/nginx-identity.conf), and replace the domain, certificate, project ID and sign-in service. The second file contains the proxy secret, so set its mode to 0600. Another proxy must do the following.

| Path | What the proxy must do |
|---|---|
| All | Overwrite `Authorization`, `X-Bloodhound-Project` and `X-Bloodhound-User`. Never pass on the browser's values. Never return the secret to the browser. |
| All except `/mcp/` | Keep the original `Host` and `Sec-Fetch-Site` for the cross-site write check. |
| `/api/` | Return 401 when the user is not signed in, so that the page can show the sign-in notice. Do not redirect, cache or compress. |
| `/`, `/explore.html`, `/brand/`, `/v/` | Forward the web resources. With an allow list, allow all four. |
| `/mcp/` (optional) | Keep the agent's `Authorization`, clear both identity headers and send `127.0.0.1:8765` as `Host`. See [agent tools](agents.md). |

Set the read timeout to at least 75 seconds, because one adapter query can take 45 seconds. Testing an AI connection can take longer, so adjust it to the channel timeout. For several projects, the example uses one domain per project. The web pages cannot switch projects.

Run `nginx -t` before you load the configuration.

## 5. Release the program

Set these variables in the deploy account's environment. With GitLab, use protected variables and let the `deploy` job run the release.

```sh
export BH_RELEASE_ROOT=/opt/bloodhound
export BH_ACTIVATE=/usr/local/sbin/bloodhound-activate
export BH_PROBE_CONFIG=/etc/bloodhound/probe.curl
```

Run the read-only preflight first, then release. `sha` is the full lowercase SHA of the approved version, and `.local/dist` is the original artifact.

```sh
set -eu
: "${sha:?Set the full SHA of the approved version}"
python3 -B ci/release.py verify .local/dist "$sha"
python3 -B ci/release.py preflight .local/dist "$sha"
python3 -B ci/release.py deploy .local/dist "$sha"
```

- `preflight` checks the artifact, directory permissions, current version and any content with the same SHA. It creates no directories, makes no connections and restarts nothing.
- `deploy` keeps `releases/<SHA>`, switches `current` atomically and runs `BH_ACTIVATE`. The activation program must confirm within 120 seconds that the service is ready. The example restarts the service and queries the catalog.
- Only one deployment can run on a host at a time.

Before you deploy, also check disk space, backups and the current SHA. CI artifacts are kept for only seven days, so store a trusted artifact of the previous version yourself.

## 6. Confirm the launch

```sh
set -eu
test "$(readlink "$BH_RELEASE_ROOT/current")" = "$BH_RELEASE_ROOT/releases/$sha"
systemctl is-active --quiet bloodhound.service
code=$(curl -q --config "$BH_PROBE_CONFIG" --noproxy '*' --silent --max-time 60 \
  --output /dev/null --write-out '%{http_code}' http://127.0.0.1:8765/api/catalog)
test "$code" = 200
```

Then check through the proxy from another computer:

| Action | Expected |
|---|---|
| Open the home page without signing in | Redirects to sign-in or shows **Company sign-in** |
| Call `/api/catalog` without signing in | 401 |
| Open the home page as a `reader` | Shows the operation catalog, with your account at the top right |
| Call `/api/settings` as a `reader` | 403 |
| Connect to port 8765 from another host | Cannot connect |

HTTP 200 can still come with data gaps. Next, check content and access with the [site acceptance checklist](acceptance.md), and turn on [AI review](providers.md) or [agent tools](agents.md) only after it passes.

## Upgrade

1. Back up `/etc/bloodhound` and `/var/lib/bloodhound`, and note the current SHA.
2. Read the [upgrade steps for specific versions](operations.md#upgrade-steps-for-specific-versions).
3. Repeat steps 5 and 6. After the restart, waiting reviews continue, and reviews already sent are not sent again.
4. Open an existing report and confirm that you can still read it.

## Failure and rollback

If the startup check fails, `deploy` switches back to the previous version and runs the startup check again. If the first deployment fails, it removes `current` and keeps the version for investigation. If it still fails after the rollback, check the [service, settings and database](operations.md#troubleshooting).

Before a manual rollback, pause traffic, confirm that the old version is compatible with the current settings and report format, and get approval.

```sh
set -eu
sha=${OLD_SHA:?Set the old version SHA}
python3 -B ci/release.py preflight "${OLD_DIST:?Set the old artifact directory}" "$sha"
python3 -B ci/release.py deploy "$OLD_DIST" "$sha"
```

Afterwards, repeat step 6 with the old SHA. A rollback does not change reports or the database.

If damaged files in the current version make preflight refuse to run, stop the service and save the current state. Then rebuild from the trusted old package in a clean root directory and adjust the unit to match. After a failed first start, also confirm that no process is left behind.
