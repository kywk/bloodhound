# 官網雙語互動回歸（2026-12-29）

公開首頁合成案例：手動展開 Checkout 路徑、收合預設 Billing 路徑，選 Direct LLM 再執行分析。原先切換 EN → 繁中會收合 Checkout 並遺失 AI Preview 狀態。修正後同語系不重繪，雙向切換保留兩個展開狀態、分析結果與模式、搜尋與篩選。切換案例明確重設；全部展開／收合也保留。

重播：以 Node 24 組裝 `sh site/build.sh <隔離輸出>`，以 localhost 靜態伺服器開啟輸出。使用 Python Playwright、隔離 Chromium 執行 `CHROME=<Chromium> python3 -B tests/site_locale.py http://127.0.0.1:<port>/`，通過；JavaScript 語法檢查通過。文件檢查因 Ruby 未安裝而未完成。未執行核心 Go/正式站點、真實 AI 或正式部署測試。

## 1.3.0 真實 Demo 分頁

上方為舊版模擬介面的重播紀錄。新版在隔離副本以 Node 22.24.0、Python 3.13.15、Playwright 1.65.2 及本機 Chrome 執行 `CHROME=<Chrome 執行檔> python3 -B tests/site_locale.py`。未指定 URL 時腳本以 `sh site/build.sh` 組裝至暫存目錄，開啟本機回環服務，測完自動關閉並清除輸出。也可傳入已組裝的站點 URL。

1400 × 900 下以合成含稅案例重播 EN → 繁中 → EN 及重按目前語系。分頁與預覽標題同步翻譯，未儲存編輯、報告統計、個別路徑與全部展開／收合、搜尋與判定篩選、探索內部方法展開狀態均保留。改選幣別案例重新分析後篩選重設。語系回歸、腳本語法與文件檢查通過。未驗證正式部署或遠端 Runner。

## 1.3.3 頂欄品牌圖

2026-12-29 在隔離副本用 Go 1.27.4、Node 22.24.0、Playwright 1.65.2 和 Chromium 159 重播。以 `go build -o ../bloodhound .` 建置內嵌 web 的服務，使用 `-demo` 與獨立報告目錄。執行 `python3 -B tests/web_shell.py 18765`，1440、1024、720、390、320 px 均通過。合成管理者及攔截目錄回應的非管理者共用無白框圖標，保留鍵盤焦點環與 AI 設定權限差異。401 重試、手機導覽、Esc 和帳號選單邊界通過。

用 `sh site/build.sh <輸出目錄>` 組裝靜態站，確認 Demo 的 shell.css 與產品相同。執行 `python3 -B tests/site_locale.py <站點網址>` 通過。完整 Demo 使用合成管理者，瀏覽器攔截 API 並在分頁內保存報告。預覽共用 Demo，隱藏頂欄並分開呈現編輯與報告。另以 1440 × 900 驗證探索兩側內容面板可收合及展開，320 × 680 時帳號選單位於 x=40 至 304 px。無產品導覽側欄或底部選單。未測正式站點、代理及遠端 Runner。
