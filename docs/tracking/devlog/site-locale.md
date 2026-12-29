# 官網雙語互動回歸（2026-12-29）

公開首頁合成案例：手動展開 Checkout 路徑、收合預設 Billing 路徑，選 Direct LLM 再執行分析。原先切換 EN → 繁中會收合 Checkout 並遺失 AI Preview 狀態。修正後同語系不重繪，雙向切換保留兩個展開狀態、分析結果與模式、搜尋與篩選。切換案例明確重設；全部展開／收合也保留。

重播：以 Node 24 組裝 `sh site/build.sh <隔離輸出>`，以 localhost 靜態伺服器開啟輸出。使用 Python Playwright、隔離 Chromium 執行 `CHROME=<Chromium> python3 -B tests/site_locale.py http://127.0.0.1:<port>/`，通過；JavaScript 語法檢查通過。文件檢查因 Ruby 未安裝而未完成。未執行核心 Go/正式站點、真實 AI 或正式部署測試。

## 1.3.0 真實 Demo 分頁

上方為舊版模擬介面的重播紀錄。新版在隔離副本以 Node 22.24.0、Python 3.13.15、Playwright 1.65.2 及本機 Chrome 執行 `CHROME=<Chrome 執行檔> python3 -B tests/site_locale.py`。未指定 URL 時腳本以 `sh site/build.sh` 組裝至暫存目錄，開啟本機回環服務，測完自動關閉並清除輸出。也可傳入已組裝的站點 URL。

1400 × 900 下以合成含稅案例重播 EN → 繁中 → EN 及重按目前語系。分頁與預覽標題同步翻譯，未儲存編輯、報告統計、個別路徑與全部展開／收合、搜尋與判定篩選、探索內部方法展開狀態均保留。改選幣別案例重新分析後篩選重設。語系回歸、腳本語法與文件檢查通過。未驗證正式部署或遠端 Runner。
