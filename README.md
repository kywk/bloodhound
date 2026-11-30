# Bloodhound

Bloodhound 從 Java 消費端擷取 API 欄位使用證據，依指定版本分析契約變更，並在網頁報告列出直接影響、多跳路徑與覆蓋缺口。

- 從[命令列指南](docs/guides/cli.md)執行合成案例，產生快照並分析欄位異動。
- 依[網站指南](docs/guides/web-report.md)啟動報告介面，查看各條路徑與來源行號。
- 依[背景判讀指南](docs/guides/gateway.md)設定 Corgi 消費端與站點權限。公開 A–H 重播與分項量測見 [BH-10 fixtures](fixtures/bh-10/README.md)。
- 擷取器與分析引擎位於 [bloodhound](bloodhound/)，網站位於 [bloodhound_report](bloodhound_report/)。測試資料見 [fixtures](fixtures/)。
