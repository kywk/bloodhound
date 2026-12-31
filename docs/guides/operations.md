# 維運手冊

[English](../en/guides/operations.md) | 繁體中文

[部署](deployment.md) · [設定參考](configuration.md) · [站點驗收](acceptance.md)

路徑沿用[部署指南](deployment.md#2-準備主機)的配置。

## 日常檢查

| 檢查 | 方式 | 需要處理的情況 |
|---|---|---|
| 服務可用 | [部署指南的上線確認](deployment.md#6-確認上線) | 非 200 或逾時 |
| 資料完整 | 讀取 `/api/catalog` 的 `gaps` | 出現新的缺口。服務正常時也可能有缺口 |
| 查詢時間 | 代理日誌的回應時間 | 接近 45 秒，轉接器即將逾時 |
| 判讀結果 | 報告的 `ai.status` | `failed`、`uncertain` 或 `restricted` 增加 |
| 磁碟 | `/var/lib/bloodhound` 用量 | 報告不會自動清除 |

服務只在啟動、停止失敗與無法保存判讀狀態時寫日誌，以 `journalctl -u bloodhound.service` 查看。它不記錄請求、使用者或操作名稱，請由代理保存存取紀錄。代理日誌的網址可能含操作識別碼，依站點規定限制讀取。

## 備份與還原

需要備份 `/etc/bloodhound` 與 `/var/lib/bloodhound`。兩者都含敏感資料，備份須加密並限制讀取。報告以更名方式寫入，服務執行中也可以複製。

還原時依序執行：

1. 停止服務，保存現況。
2. 還原設定與資料目錄，核對擁有者與權限。
3. 還原契約檔與 Raggle 資料庫到相容的版本。缺少原版本時，報告會回傳 404。
4. 啟動服務，以原建案者開啟數份報告。

還原的備份若含判讀中的案件，啟動後會查詢原任務，不會重新送件。`queued` 的案件會送件，若當時其實已完成，可能重複計費，請先盤點。

## 清理舊報告

保留期限由站點決定。先列出 180 天未更新的報告，核對後再刪除。刪除後原連結回傳 404，無法復原。

```sh
find /var/lib/bloodhound -path '*/reports/*.json' -mtime +180 -print
```

## 調整使用者權限

修改 `site.json` 的 `readers`，下一次請求就會生效。以 root 執行，先複製一份再修改。`-p` 會保留群組與權限，否則服務讀不到新檔，全站會回傳 401。

```sh
cp -p /etc/bloodhound/site.json /etc/bloodhound/site.new.json
```

修改 `site.new.json` 後試啟動，通過才更名覆蓋。

```sh
set -eu
new=/etc/bloodhound/site.new.json
data=$(mktemp -d)
set -a; . /etc/bloodhound/runtime.env; set +a
timeout 3 /opt/bloodhound/current/bloodhound -listen 127.0.0.1:0 -site "$new" -data "$data" || test $? = 124
rm -r "$data"
mv "$new" /etc/bloodhound/site.json
```

設定有誤時，程式會立即結束並顯示原因，原設定不受影響。移除的使用者無法再開啟自己的報告，由他們綁定的 Agent 查詢也會停用。

## 更換密鑰

| 密鑰 | 步驟 |
|---|---|
| 代理密鑰 | 同時更新 `runtime.env`、代理的身分設定與 `probe.curl`，重啟服務後重新載入代理。兩步之間的請求會得到 401。 |
| Agent 密鑰 | 更新 `runtime.env`，重啟服務，再通知 Agent 維護者。 |
| AI 出站密鑰 | 先[盤點判讀中的案件](#盤點判讀中的案件)，清空後更新並重啟，再由管理者測試連線。 |
| 資料庫連線 | 更新 `runtime.env` 並重啟，確認目錄沒有新的缺口。 |

## 盤點判讀中的案件

以服務帳號執行。輸出只含專案、報告 ID、管道、狀態及有無任務 ID。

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

## 疑難排解

| 現象 | 原因與處理 |
|---|---|
| 啟動失敗：`請綁定本機迴路 IP` | `-listen` 只能用迴路位址，對外服務由代理處理。 |
| 啟動失敗：`missing projects or proxy key` | 沒有專案，或 `proxyKeyEnv` 指名的變數為空。 |
| 啟動失敗：`invalid project configuration` | 專案 ID 重複或格式不符，缺少讀者、環境或資料來源，或 `mcpKeyEnv` 與代理密鑰共用。 |
| 啟動失敗：`explorer needs its own key` | `explorer.keyEnv` 與其他用途共用變數。 |
| 全站突然 401 | `site.json` 格式錯誤、服務帳號無法讀取，或代理密鑰不一致。先核對檔案權限，再以試啟動核對內容。 |
| 單一使用者 401 | 不在該專案的 `readers`，或代理傳來的識別碼不同，例如大小寫或網域後綴。 |
| 寫入回傳 403 | 代理改動了 `Host` 或 `Sec-Fetch-Site`。使用者不是管理者時，設定頁也會回傳 403。 |
| 頁面空白、腳本 404 | 代理沒有放行 `/v/`。 |
| `/mcp/` 回傳 `invalid Host header` | 代理須將 `Host` 改為 `127.0.0.1:8765`。 |
| 「知識庫無法查詢或授權已失效」 | 轉接器執行失敗或超過 45 秒。以服務帳號執行同一命令，核對 Python 環境、資料庫連線與角色。 |
| 「無法載入專案契約與對照」 | 契約檔不存在、無法讀取或 JSON 有誤。 |
| 「操作版本重複」 | 兩個來源提供同一操作與版本，SAP 與 Raggle 應使用不同的服務名稱。 |
| 舊報告回傳 404 | 使用者已失去讀權，或[契約](contracts.md#更新契約檔)、索引與建案時不同。 |
| 目錄出現「AI 設定目前無法使用」 | 後台設定的目的地已從 `destinations` 移除。補回核准項目，或移出 `<專案>/settings.json` 改用站點預設。 |
| 判讀停在 `uncertain` | 無法確認對方是否受理，不會自動重送。以報告 ID 向對方對帳。 |

AI 狀態的完整說明見[管道指南](providers.md#逾時重啟與查件)。

## 特定版本的升級步驟

### 升級至 Rudy 版本

判讀管道改用 Rudy 後，設定與報告格式不變，不需轉換。升級前先盤點在途工作，否則變更設定會使未完成的案件成為 `restricted`。

1. **建置環境**　升級至 Go 1.26 以上，並確認建置主機能取得 `go.mod` 指定的 Rudy 版本。
2. **停止收件**　在站點代理暫時拒絕 `POST /api/reports`，保持舊版執行與報告讀取。
3. **盤點**　依[盤點步驟](#盤點判讀中的案件)確認在途工作。
4. **等待清空**　重複盤點，直到沒有 `queued` 與 `running`。`uncertain` 不會自動重查，請用報告 ID 作為訊息識別碼，與來源人工對帳。
5. **停止舊版並備份**　複製站點設定與資料目錄。
6. **修正 Corgi Project**　將 `destinations`、`settings.providers` 及資料目錄中 `<專案>/settings.json` 的 slug 改為相同的正式 ID。
   同時檢查各管道網址，主機名稱含底線（`_`）時須先改用其他名稱。新版不接受，會使該專案的設定無法讀取。
7. **啟用新版**　依[部署流程](deployment.md#5-發布程式)切換，由管理者逐一測試連線，以合成案件核對判讀後恢復收件。Corgi Agent 須提供執行回條。

無法等到清空時，不要變更這些案件使用的管道設定。新版啟動後依下表處理，任何情況都不會重送已開始的工作。

| 停止時的狀態 | 新版的處理 |
|---|---|
| `queued` | 尚未送件，重新核對授權後送出一次。Corgi 若仍使用 slug 會在送件前失敗。 |
| `running`，有任務 ID | 以原設定的目標查件。設定已變更或撤權時標為 `restricted`。 |
| `running`，沒有任務 ID，Corgi | 依原訊息識別碼查回。查無時標為 `uncertain`。 |
| `running`，沒有任務 ID，其他管道 | 標為 `uncertain`，由人員對帳。 |

需要回復時，先停止收件並清空新版的在途工作，再切回舊程式包。正式 ID 在舊版同樣有效。
