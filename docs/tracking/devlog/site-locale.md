# 官網雙語互動回歸（2026-12-29）

公開首頁合成案例：手動展開 Checkout 路徑、收合預設 Billing 路徑，選 Direct LLM 再執行分析。原先切換 EN → 繁中會收合 Checkout 並遺失 AI Preview 狀態。修正後同語系不重繪，雙向切換保留兩個展開狀態、分析結果與模式、搜尋與篩選。切換案例明確重設；全部展開／收合也保留。

重播：以 Node 24 組裝 `sh site/build.sh <隔離輸出>`，以 localhost 靜態伺服器開啟輸出。使用 Python Playwright、隔離 Chromium 執行 `CHROME=<Chromium> python3 -B tests/site_locale.py http://127.0.0.1:<port>/`，通過；JavaScript 語法檢查通過。文件檢查因 Ruby 未安裝而未完成。未執行核心 Go/正式站點、真實 AI 或正式部署測試。
