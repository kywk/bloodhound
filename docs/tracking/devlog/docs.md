# BH-38 文件重整與部署指南重播

2026-12-29，基準 `4f14c52`。使用合成資料、Docker 29.10.2、`nginx:alpine` 與 `debian:bookworm-slim`，產物放在 `~/workspace/tests/bloodhound/deploy-docs-1229/`。

## 調整

- 原站點指南混合設定、SAP 契約、API、MCP 與升級步驟，拆為[設定參考](../../guides/configuration.md)、[契約](../../guides/contracts.md)、[API](../../guides/api.md)、[Agent 工具](../../guides/agents.md)和[維運手冊](../../guides/operations.md)。原檔已移除，站內連結全部更新。
- 主機部署由 `ci/README.md` 移至[部署設定指南](../../guides/deployment.md)，放行條件移至[任務表](../tasks.md#放行條件)。
- 新增[使用指南](../../guides/user-guide.md)、[開發指南](../../guides/development.md)、[文件索引](../../README.zh-TW.md)與 [ADR 0010](../../adr/0010-cache-without-authorization.md)。
- 服務範例加上 `StateDirectoryMode=0700`，資料目錄不再使用 systemd 預設的 0755。

## 重播結果

| 項目 | 觀察 |
|---|---|
| [nginx 範例](../../examples/nginx.conf) | `nginx -t` 通過。未登入開首頁轉址、呼叫 API 得到 401。名單外使用者 401，讀者開設定 403。偽造的三個身分標頭都被覆寫。 |
| 寫入檢查 | 同源建案 201，跨站建案 403。 |
| 快取與壓縮 | `/v/` 帶 `immutable`，API 帶 `no-store` 並壓縮。 |
| MCP | 代理保留原網域的 `Host` 時遭 403 拒絕。改送 `127.0.0.1:8765` 後查詢成功，用錯密鑰得到 401。 |
| 設定生效 | 移除讀者後下一次請求即 401。`site.json` 損壞時全站 401，還原後恢復，不需重啟。 |
| 契約異動 | 清空契約後舊報告 404，還原後可讀。 |
| 部署指令 | 直接擷取指南的程式區塊執行。首次發布、升級、回復後均重啟服務並回應 200。 |
| 維運指令 | 損壞的新設定在試啟動時被擋下，原服務不受影響。移除讀者與盤點指令可用。 |

重播時發現以 `cp` 複製設定會失去群組，服務讀不到新檔，手冊因此改用 `cp -p`。

## 未涵蓋

systemd 以腳本替身執行，登入服務為固定回應的替身。尚未驗證 polkit 規則、實機 systemd、真實登入服務、Raggle 轉接器的主機安裝與備份還原。

## 2027-01-01 中英文件

7 份 README 改為英文並各附 `README.zh-TW.md`，10 份指南、2 份架構、2 份規格與詞彙表新增英文版，放在 `docs/en/`。根 README 改為主視覺、用途、做法、快速開始、文件與參與，環境設定移到[開發指南](../../guides/development.md#準備環境)。`AGENTS.md`、`DESIGN.md`、ADR 與追蹤紀錄只有中文。

- [check_docs.py](../../../ci/check_docs.py) 新增成對檢查，涵蓋互相連結、標題、表格列與欄數、程式區塊順序，以及英文內文殘留的中文。譯文是否正確須人工核對。
- 快速開始的指令在隔離副本以空白 Go 快取執行。含稅案例得到 4 有影響、2 待確認、1 已排除，探索得到 8 個節點、7 條關係。
- 用 Chromium 依英文 README 的步驟切換 English、分析與搜尋 `orders`，畫面數字與上述相同。`sh ci/check.sh` 與 `bash tests/rudy/check.sh` 通過。
- 本次未改介面與服務程式，未重跑其他瀏覽器測試與資料庫整合測試。
