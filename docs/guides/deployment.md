# 部署設定指南

[English](../en/guides/deployment.md) | 繁體中文

[設定參考](configuration.md) · [站點驗收](acceptance.md) · [維運](operations.md) · [打包與管線](../../ci/README.zh-TW.md)

在單一 Linux 主機部署 Bloodhound，由反向代理處理 TLS 與登入。依序完成下列步驟，最後以[站點驗收清單](acceptance.md)放行。只想試用時，改用 [README 的合成案例](../../README.zh-TW.md#快速開始)。

```mermaid
flowchart LR
    B["瀏覽器"] -->|HTTPS| P["反向代理"]
    A["Agent（選用）"] -->|"HTTPS /mcp/"| P
    P -->|核對登入| L["站點登入服務"]
    P -->|"127.0.0.1:8765，附身分標頭"| S["Bloodhound"]
    S --> D["私有報告目錄"]
    S --> C["SAP 契約檔"]
    S -->|每次查詢啟動一次| K["Raggle 轉接器"]
    K --> G["PostgreSQL 與索引"]
    S -.->|選用| M["AI 判讀目的地"]
```

## 1. 確認前提

| 項目 | 要求 |
|---|---|
| 主機 | 使用 systemd 的 Linux，作業系統與 CPU 架構和建置主機相同。程式不需要 Go 或 Node.js。 |
| 反向代理 | 與 Bloodhound 同一台主機，或在同一個網路命名空間。程式只監聽迴路位址，設成其他位址會拒絕啟動。 |
| 登入服務 | 能替代理核對登入狀態，並回傳使用者識別碼。Bloodhound 不處理密碼。 |
| 資料來源 | SAP 契約檔與 Raggle 轉接器至少一種。使用 Raggle 時另需 Python 3.12 以上與[轉接器依賴](../../adapters/README.zh-TW.md)。 |
| 程式包 | 由[專案管線](../../ci/README.zh-TW.md)產生，已知完整的 Git SHA。 |

## 2. 準備主機

以下路徑與[服務範例](../examples/bloodhound.service)一致。

| 路徑 | 內容 | 擁有者與權限 |
|---|---|---|
| `/opt/bloodhound` | 程式版本與 `current` 連結 | 部署帳號可寫，服務帳號唯讀 |
| `/etc/bloodhound/site.json` | [站點設定](configuration.md#站點設定檔) | `root:bloodhound`，0640 |
| `/etc/bloodhound/runtime.env` | 密鑰 | `root:root`，0600，由 systemd 讀取 |
| `/etc/bloodhound/probe.curl` | 啟動檢查用的身分標頭 | 部署帳號，0600 |
| `/var/lib/bloodhound` | 報告與後台設定 | 服務帳號，0700，由 systemd 建立 |

以 root 執行。`deploy` 換成執行部署作業的帳號。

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

服務此時還沒有程式，不要啟動。另授予部署帳號重啟 `bloodhound.service` 的權限，例如 polkit 規則，範圍只限這個 unit。

## 3. 填寫設定與密鑰

1. 修改 `/etc/bloodhound/site.json`。首次上線建議只留一個專案，刪除範本的 `mcpKeyEnv`、`explorer` 和 `destinations`，確認基本功能後再逐項開啟。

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

2. 產生代理密鑰，寫入 `/etc/bloodhound/runtime.env`，格式為 `BH_PROXY_TOKEN=值`。可用 `openssl rand -hex 32` 產生。同一值稍後填入代理。
3. 契約檔放在 `/etc/bloodhound/contracts/`，服務帳號可讀。路徑一律用絕對路徑，相對路徑會隨 `current` 換版而改變。格式見[契約與映射](contracts.md)。
4. 使用 Raggle 時，依[轉接器說明](../../adapters/README.zh-TW.md#站點設定)準備 `knowledge.json`，在專案加入 `adapter`。程式包內的轉接器位於 `/opt/bloodhound/current/adapters/knowledge.py`。資料庫連線字串同樣放在 `runtime.env`。
5. 在 `/etc/bloodhound/probe.curl` 填入三行身分標頭，使用專供檢查的低權限讀者。這個檔案含密鑰，不要輸出或開啟 shell 追蹤。

   ```text
   header = "Authorization: Bearer 代理密鑰"
   header = "X-Bloodhound-Project: demo"
   header = "X-Bloodhound-User: analyst"
   ```

## 4. 設定反向代理

以 [nginx.conf](../examples/nginx.conf) 和 [nginx-identity.conf](../examples/nginx-identity.conf) 為起點，替換網域、憑證、專案 ID 與登入服務。後者含代理密鑰，權限設為 0600。使用其他代理時，須做到以下各點。

| 路徑 | 代理要做的事 |
|---|---|
| 全部 | 覆寫 `Authorization`、`X-Bloodhound-Project`、`X-Bloodhound-User`，不沿用瀏覽器送來的值。密鑰不得回傳給瀏覽器。 |
| 全部（`/mcp/` 除外） | 保留原始 `Host` 與 `Sec-Fetch-Site`，供跨站寫入檢查使用。 |
| `/api/` | 未登入回傳 401，讓頁面顯示驗證提示。不轉址、不快取、不另外壓縮。 |
| `/`、`/explore.html`、`/brand/`、`/v/` | 轉送網頁資源。採白名單時四項都要放行。 |
| `/mcp/`（選用） | 保留 Agent 的 `Authorization`，清除兩個身分標頭，`Host` 改送 `127.0.0.1:8765`。見 [Agent 工具](agents.md)。 |

讀取逾時設為 75 秒以上，因為轉接器單次查詢可達 45 秒。測試 AI 連線的時間可能更長，依管道逾時調整。多個專案時，範例以不同網域對應不同專案。網頁沒有切換專案的功能。

載入前先執行 `nginx -t`。

## 5. 發布程式

在部署帳號的環境設定以下變數。GitLab 使用者改設為受保護變數，由 `deploy` 作業執行。

```sh
export BH_RELEASE_ROOT=/opt/bloodhound
export BH_ACTIVATE=/usr/local/sbin/bloodhound-activate
export BH_PROBE_CONFIG=/etc/bloodhound/probe.curl
```

先執行唯讀預檢，再發布。`sha` 是已核准版本的完整小寫 SHA，`.local/dist` 是原始產物。

```sh
set -eu
: "${sha:?請指定已核准版本的完整 SHA}"
python3 -B ci/release.py verify .local/dist "$sha"
python3 -B ci/release.py preflight .local/dist "$sha"
python3 -B ci/release.py deploy .local/dist "$sha"
```

- `preflight` 檢查產物、目錄權限、現行版本與同 SHA 的內容，不建目錄、不連線、不重啟。
- `deploy` 保留 `releases/<SHA>`，原子切換 `current`，再執行 `BH_ACTIVATE`。啟動程式須在 120 秒內確認就緒，範例會重啟服務並查詢目錄。
- 同一主機同時只允許一個部署程序。

部署前另核對磁碟空間、備份與原 SHA。CI 產物只保留七天，請自行保存前一版的可信產物。

## 6. 確認上線

```sh
set -eu
test "$(readlink "$BH_RELEASE_ROOT/current")" = "$BH_RELEASE_ROOT/releases/$sha"
systemctl is-active --quiet bloodhound.service
code=$(curl -q --config "$BH_PROBE_CONFIG" --noproxy '*' --silent --max-time 60 \
  --output /dev/null --write-out '%{http_code}' http://127.0.0.1:8765/api/catalog)
test "$code" = 200
```

再從另一台電腦經代理核對：

| 操作 | 預期 |
|---|---|
| 未登入開啟首頁 | 導向登入，或顯示「企業驗證入口」 |
| 未登入呼叫 `/api/catalog` | 401 |
| 以 `reader` 登入開啟首頁 | 看到操作目錄，右上顯示自己的帳號 |
| 以 `reader` 呼叫 `/api/settings` | 403 |
| 從其他主機連 8765 連接埠 | 無法連線 |

HTTP 200 仍可能有資料缺口。接著依[站點驗收清單](acceptance.md)核對內容與授權，通過後再開啟 [AI 判讀](providers.md)或 [Agent 工具](agents.md)。

## 升級

1. 備份 `/etc/bloodhound` 與 `/var/lib/bloodhound`，記下現行 SHA。
2. 查看[特定版本的升級步驟](operations.md#特定版本的升級步驟)。
3. 重複步驟 5 與 6。重啟後，等候中的判讀會繼續，已送出的不會重送。
4. 開啟一份既有報告，確認內容仍可讀。

## 失敗與回復

啟動檢查失敗時，`deploy` 會切回前一版並再執行一次啟動檢查。首次部署失敗則移除 `current`，保留該版本供排查。回復後仍失敗時，檢查[服務、設定與資料庫](operations.md#疑難排解)。

手動回復前先暫停流量，確認舊版與目前設定、報告格式相容，經核准後執行。

```sh
set -eu
sha=${OLD_SHA:?請指定舊版 SHA}
python3 -B ci/release.py preflight "${OLD_DIST:?請指定舊版產物目錄}" "$sha"
python3 -B ci/release.py deploy "$OLD_DIST" "$sha"
```

完成後以舊 SHA 重做步驟 6。回復程式不會變動報告或資料庫。

現行檔案損毀使預檢拒絕時，先停止服務並保存現況，再於乾淨的根目錄以可信舊包重建，同步調整 unit。首次啟動失敗也要確認沒有殘留程序。
