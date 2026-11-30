# Bloodhound

Bloodhound 從 Java 消費端擷取 API 欄位使用證據，依指定版本分析契約變更，並在網頁報告列出直接影響、多跳路徑與覆蓋缺口。

- 從[命令列指南](docs/guides/cli.md)執行合成案例，產生快照並分析欄位異動。
- 依[網站指南](docs/guides/web-report.md)啟動報告介面，查看各條路徑與來源行號。
- 擷取器與分析引擎位於 [bloodhound](bloodhound/)，網站位於 [bloodhound_report](bloodhound_report/)。測試資料見 [fixtures](fixtures/)。
