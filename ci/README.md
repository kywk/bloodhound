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

[check.sh](check.sh) 執行 Go 模組驗證、格式、靜態分析、競態測試、網頁語法、探索模型、報告輪詢與摘要單元測試、Java 合成行為、Python 轉接器和發布測試，再以 [check_docs.py](check_docs.py) 核對相對連結、標題、程式區塊語法、CI 說明和兩份 GitLab YAML。兩份 YAML 的語法檢查不能取代實際 Runner 的驗收。

## 發布作業

| GitLab 作業 | 行為 |
|---|---|
| `verify` | 執行快速驗證，失敗時中止打包。使用支援 Go race detector 的主機。 |
| `service-indexes` | 已設定 `RAGGLE_CHECKOUT` 時，另跑[真實索引器重播](../docs/examples/ci/README.md#重播)。Runner 須具備該環境。 |
| `integration` | 受保護預設分支 push 且 `BH_INTEGRATION=1` 時，以專用 Runner 執行[資料庫整合](#重播整合測試)。 |
| `package` | [release.py](release.py) 的 `build` 建立本機平台的 Go 執行檔、內嵌網站、Python 轉接器、合成案例、站點範本和服務 CI 工具。產物保留七天。 |
| `deploy` | 僅受保護預設分支的 push 可手動啟動。使用 `bloodhound-deploy` Runner 與 `production` 環境，依序部署。 |

建置與部署主機應使用相同的作業系統和 CPU 架構。Runner 須事先安裝工具。正式環境建議設定受保護的 Runner、環境和變數，限制手動部署權。程式包不含站點設定、金鑰、報告、真實來源、Raggle Python 環境或資料庫。

## 單機部署

1. 將站點設定、讀者身分、[Python 依賴及私有索引](../adapters/README.md)配置在版本目錄之外。依[站點指南](../docs/guides/site.md)建立服務帳號和反向代理。範例 [bloodhound.service](../docs/examples/bloodhound.service) 使用 `/opt/bloodhound/current`、`/etc/bloodhound/site.json` 和 `/var/lib/bloodhound`。請在主機上先安裝 unit、建立 `/etc/bloodhound/runtime.env` 並載入 unit。
2. 將 `BH_RELEASE_ROOT` 設為主機上的絕對路徑，例如 `/opt/bloodhound`。Runner 可寫入，服務帳號只需讀取程式版本。在該主機同時只允許一個部署程序。
3. `BH_ACTIVATE` 指向主機上已審核的執行檔。它收到新版絕對路徑後，應重啟服務並在 120 秒內確認就緒，失敗回傳非零。可將 [activate-systemd.sh](activate-systemd.sh) 安裝到 checkout 外並授予該 unit 的重啟權。此範例另需 curl 和 `BH_PROBE_CONFIG`，後者指向只允許部署帳號讀取的 curl 設定檔，包含[站點驗證標頭](../docs/guides/site.md#站點身分與設定)。探測 `127.0.0.1:8765/api/catalog` 回應 200 表示目錄入口可用，仍應檢查實際索引缺口。
4. 先完成下方唯讀預檢。在受保護的 GitLab 環境啟動 `deploy`。等價命令為 `python3 -B ci/release.py deploy .local/dist "$CI_COMMIT_SHA"`。此命令會更換執行版本，只在目標主機執行。

`verify` 和 `deploy` 會比對完整 commit、固定檔案清單和 SHA-256，拒絕符號連結及額外檔案。校驗碼用於偵測檔案不一致，產物來源需由受信任的 GitLab 工作保證。部署會保留 `releases/<SHA>`，原子切換 `current` 連結。相同 SHA 的檔案內容不符時拒絕覆寫。

### 唯讀預檢與健康確認

沿用打包時的完整小寫 SHA 與原始產物。部署帳號先設定上述兩個絕對路徑，使用 systemd 範例時另設 `BH_PROBE_CONFIG`。服務環境檔依 [site.example.json](../docs/examples/site.example.json) 的環境變數名稱注入不同密鑰，停用未使用的選配管道。探測檔權限設為 0600，僅放三行 curl 的 `header = "名稱: 值"`，依站點指南填入代理授權及專用低權限讀者的專案與使用者。勿輸出檔案或開啟 shell 追蹤。

```sh
set -eu
: "${sha:?請指定已核准版本的完整 SHA}"
export BH_RELEASE_ROOT BH_ACTIVATE
python3 -B ci/release.py preflight .local/dist "$sha"
```

預檢只讀取產物及檔案系統狀態，檢查啟動檔可執行、目錄權限、現行版本及同 SHA 目標的一致性。首次可沒有版本根目錄。根目錄與 releases 本身不可是連結。預檢不建目錄、不連線、不執行啟動檔。正式 deploy 會重查。部署前另核對磁碟空間、服務帳號讀取權、平台、探測檔與重啟授權，備份設定和資料並記下原 SHA。保留前版可信產物，避免只依賴七天的 CI 保存期。

發布後在主機執行以下唯讀查核，確認連結與服務均正確。另以授權讀者依[站點驗收清單](../docs/guides/acceptance.md)核對目錄版本、缺口、撤權與舊報告。HTTP 200 仍可能含缺口。

```sh
set -eu
test "$(readlink "$BH_RELEASE_ROOT/current")" = "$BH_RELEASE_ROOT/releases/$sha"
systemctl is-active --quiet bloodhound.service
code=$(curl -q --config "$BH_PROBE_CONFIG" --noproxy '*' --silent --max-time 15 \
  --output /dev/null --write-out '%{http_code}' http://127.0.0.1:8765/api/catalog)
test "$code" = 200
```

### 部署失敗

若啟動檢查失敗，已有舊版時自動切回並再執行一次啟動檢查。首次部署失敗會移除新連結，並保留該次版本供排查。若回復後檢查仍失敗，須檢查服務、設定與資料庫。回滾不會變動報告或資料表。手動回復可用核准的舊版程式包與原 SHA 重新執行 `deploy`。

手動回復前暫停流量，先核對舊版與目前設定、報告格式相容。指定已驗證的前版產物目錄及完整 SHA，經核准後在目標主機執行，再以舊 SHA 重做健康確認。

```sh
set -eu
sha=${OLD_SHA:?請指定舊版 SHA}
python3 -B ci/release.py preflight "${OLD_DIST:?請指定舊版產物目錄}" "$sha"
python3 -B ci/release.py deploy "$OLD_DIST" "$sha"
```

若現行檔案損毀導致預檢拒絕，先停服、保全版本與連結紀錄，在乾淨根目錄以可信舊包重建並同步調整 unit。首次啟動失敗也要查核並停止殘留程序。資料需另行復原時，先保留現況，在隔離環境驗證備份及權限，經核准後停寫還原並重驗舊報告。

### 重播整合測試

[integration.sh](integration.sh) 要求 `bloodhound-integration` Runner 事先備妥 `RAGGLE_CHECKOUT`、同版用戶端、擷取器與兩個已套用 migrations 的空白測試資料庫。`BH_INDEX_TEST_DSN` 供發布和部署事件重播，`BH_GRAPH_TEST_DSN` 供 Go API 與撤權重播。兩者只可指向一次性資料庫。由 Runner 在工作開始前注入連線，結束後整體清理叢集和測試角色。請勿將管理連線設為所有作業可讀的共用變數。

請使用[驗收指引](../.agent-rules/verification.md)選擇測試層級。發布流程的本機實測結果見[驗收紀錄](../docs/tracking/devlog/ci-delivery.md)。

## 後續改善與放行條件

沿用[站點導入分工](../docs/tracking/tasks.md#站點導入)追蹤進度。兩項 P0 均通過後才評估正式放行。未驗證的探索入口與外部判讀管道維持關閉，驗收證據留在部署端私有空間。

| 優先順序與項目 | 風險 | 驗收條件 |
|---|---|---|
| P0 身分與資料隔離 | 偽造身分、沿用舊報告或共用靜態來源可能洩漏未授權內容。 | 依[站點驗收清單](../docs/guides/acceptance.md)確認 TLS、代理移除偽造標頭、拒絕匿名存取，讀者無管理權，MCP 只見綁定讀者的資料。確認靜態來源可供全專案讀取，逐項核准可外送節錄。以同版 Raggle 和一次性資料庫[重播整合測試](#重播整合測試)，核對索引與部署版本，確認跨讀者無法取用，撤權後新查詢與舊報告都隱藏受限內容。 |
| P0 發布與災難復原 | 管線綠燈可能未部署，校驗碼無法證明來源，回切程式也無法復原資料。 | 核對受保護 Runner 的作業系統與 CPU 架構、產物來源、完整 SHA 及部署作業結果。在實機依[失敗處理流程](#部署失敗)演練首次失敗無殘留程序、升級失敗回切前版、現版損毀時從乾淨目錄重建。另從獨立備份還原外部設定與報告，重驗權限，記錄復原時間與資料損失並確認符合事前約定。 |
| P1 監測與容量 | HTTP 200 可能掩蓋索引缺口，密集圖走訪受限也可能被誤判為零影響。 | 用已知答案的跨服務鏈逐跳比對欄位映射，截斷時須標示未確認項。以授權讀者模擬版本錯置及缺口，確認告警送達。量測大量快照與密集圖的查詢延遲、佇列深度及磁碟用量，訂定門檻並實測超限、備份失敗及部署失敗告警。 |
| P1 外部判讀開通前 | 送件逾時後重試可能重複計費，撤權後仍可能外送資料。 | 對核准的[判讀管道](../docs/guides/providers.md)以合成案件重播逾時與重試，逐案核對回條與帳單，確認無重複扣款。排隊期間撤權後不得送件，日誌不得露出憑證或敏感節錄。 |
| P2 定期回歸 | 瀏覽器互動或容量退化可能到上線後才被發現。 | 依[驗收指引](../.agent-rules/verification.md)排程瀏覽器重播及容量基準比對，保留每次結果，確認案例失敗或超出門檻時會通知維護者。 |

**實測界線**　[本次單機預檢紀錄](../docs/tracking/devlog/ci-delivery.md#2026-12-26-單機預檢)涵蓋本機合成驗證、打包、唯讀預檢與模擬啟動失敗回切。尚未實測正式 GitLab Runner、實機 systemd、登入代理與真實憑證、跨服務索引、PostgreSQL 整合、瀏覽器、外部模型、容量或災難還原。
