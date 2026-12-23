# 驗證、打包與部署 Bloodhound

根目錄的 [.gitlab-ci.yml](../.gitlab-ci.yml) 用來發布 Bloodhound。要替其他服務建立索引，請用[前後端範本](../docs/examples/ci/README.md)。

## 快速驗證

在 `~/workspace/` 下建立乾淨工作副本，使用 [README 的隔離設定](../README.md#試跑合成案例)。工具需求見[技術選型](../.agent-rules/tech-stack.md)。在包含要發布版本的乾淨 Git checkout 執行以下命令。

```sh
set -eu
sha=$(git rev-parse HEAD)
sh ci/check.sh
python3 -B ci/release.py build .local/dist "$sha"
python3 -B ci/release.py verify .local/dist "$sha"
```

[check.sh](check.sh) 執行 Go 模組驗證、格式、靜態分析、競態測試、網頁語法、Java 合成行為、Python 轉接器和發布測試，再以 [check_docs.py](check_docs.py) 核對相對連結、標題、程式區塊語法、CI 說明和兩份 GitLab YAML。兩份 YAML 的語法檢查不能取代實際 Runner 的驗收。

## 發布作業

| GitLab 作業 | 行為 |
|---|---|
| `verify` | 執行快速驗證，失敗時中止打包。使用支援 Go race detector 的主機。 |
| `service-indexes` | 已設定 `DOGSTACK_CHECKOUT` 時，另跑[真實索引器重播](../docs/examples/ci/README.md#重播)。Runner 須具備該環境。 |
| `integration` | 受保護預設分支 push 且 `BH_INTEGRATION=1` 時，以專用 Runner 執行[資料庫整合](#重播整合測試)。 |
| `package` | [release.py](release.py) 的 `build` 建立本機平台的 Go 執行檔、內嵌網站、Python 轉接器、合成案例、站點範本和服務 CI 工具。產物保留七天。 |
| `deploy` | 僅受保護預設分支的 push 可手動啟動。使用 `bloodhound-deploy` Runner 與 `production` 環境，依序部署。 |

建置與部署主機應使用相同的作業系統和 CPU 架構。Runner 須事先安裝工具。正式環境建議設定受保護的 Runner、環境和變數，限制手動部署權。程式包不含站點設定、金鑰、報告、真實來源、Dogstack Python 環境或資料庫。

## 單機部署

1. 將站點設定、讀者身分、[Python 依賴及私有索引](../adapters/README.md)配置在版本目錄之外。依[站點指南](../docs/guides/site.md)建立服務帳號和反向代理。範例 [bloodhound.service](../docs/examples/bloodhound.service) 使用 `/opt/bloodhound/current`、`/etc/bloodhound/site.json` 和 `/var/lib/bloodhound`。請在主機上先安裝 unit、建立 `/etc/bloodhound/runtime.env` 並載入 unit。
2. 將 `BH_RELEASE_ROOT` 設為主機上的絕對路徑，例如 `/opt/bloodhound`。Runner 可寫入，服務帳號只需讀取程式版本。在該主機同時只允許一個部署程序。
3. `BH_ACTIVATE` 指向主機上已審核的執行檔。它收到新版絕對路徑後，應重啟服務並在 120 秒內確認就緒，失敗回傳非零。可將 [activate-systemd.sh](activate-systemd.sh) 安裝到 checkout 外並授予該 unit 的重啟權。此範例另需 curl 和 `BH_PROBE_CONFIG`，後者指向只允許部署帳號讀取的 curl 設定檔，包含[站點驗證標頭](../docs/guides/site.md#站點身分與設定)。探測 `127.0.0.1:8765/api/catalog` 回應 200 表示目錄入口可用，仍應檢查實際索引缺口。
4. 在受保護的 GitLab 環境啟動 `deploy`。等價命令為 `python3 -B ci/release.py deploy .local/dist "$CI_COMMIT_SHA"`。此命令會更換執行版本，只在目標主機執行。

`verify` 和 `deploy` 會比對完整 commit、固定檔案清單和 SHA-256，拒絕符號連結及額外檔案。校驗碼用於偵測檔案不一致，產物來源需由受信任的 GitLab 工作保證。部署會保留 `releases/<SHA>`，原子切換 `current` 連結。相同 SHA 的檔案內容不符時拒絕覆寫。

### 部署失敗

若啟動檢查失敗，已有舊版時自動切回並再執行一次啟動檢查。首次部署失敗會移除新連結，並保留該次版本供排查。若回復後檢查仍失敗，須檢查服務、設定與資料庫。回滾不會變動報告或資料表。手動回復可用核准的舊版程式包與原 SHA 重新執行 `deploy`。

### 重播整合測試

[integration.sh](integration.sh) 要求 `bloodhound-integration` Runner 事先備妥 `DOGSTACK_CHECKOUT`、同版用戶端、擷取器與兩個已套用 migrations 的空白測試資料庫。`BH_INDEX_TEST_DSN` 供發布和部署事件重播，`BH_GRAPH_TEST_DSN` 供 Go API 與撤權重播。兩者只可指向一次性資料庫。由 Runner 在工作開始前注入連線，結束後整體清理叢集和測試角色。請勿將管理連線設為所有作業可讀的共用變數。

請使用[驗收指引](../.agent-rules/verification.md)選擇測試層級。發布流程的本機實測結果見[驗收紀錄](../docs/tracking/devlog/ci-delivery.md)。
