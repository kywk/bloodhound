# Bloodhound P3 PostgreSQL 驗收

後續的服務索引與 Bloodhound 發布流程見[完整 CI/CD 驗收](ci-delivery.md)。

此為舊版歷史紀錄。對應的命令與程式已隨 Go 重構退役。新版請見 [Go 服務驗收](go-rebuild.md)。

使用 JDK 21.0.9、Python 3.12.16、PostgreSQL 16.16 與 Dogstack snapshot-v2。測試透過獨立的合成資料庫與登入角色執行，結束後清理。

## 歷史命令（已退役）

舊版驗收當時設定 `BLOODHOUND_TEST_DSN` 為本機 PostgreSQL 測試管理連線，並使用已安裝 Dogstack 相依套件的 Python 環境。

```text
export PYTHONPATH="$HOME/workspace/dogstack${PYTHONPATH:+:$PYTHONPATH}"
python3 -B -m unittest discover -s tests -v
python3 -B fixtures/bh-10/verify.py
```

| 命令 | 牆鐘時間 | 結果 |
|---|---:|---|
| `python3 -B -m unittest discover -s tests -v` | 43.78 秒 | 41 項通過。包含擷取器、Dogstack CLI 匯入與反查、Bloodhound CLI，以及網站與背景判讀。 |
| `python3 -B fixtures/bh-10/verify.py` | 21.88 秒 | Java A–E 重播及 13 項測試通過。A–E 逐路徑比對漏報與未預期均為 0。 |
| `node --check bloodhound_report/report.js` | < 1 秒 | 通過。 |

## 案例結果

| 案例 | 核對結果 |
|---|---|
| A | 2 條路徑。摘要欄位改名及搜尋送值均引用來源位置。 |
| B | 4 條路徑。保留標題投影排除，以及動態鍵值的一條待確認。 |
| C | 9 條路徑。兩條入口路徑及回呼迴圈均可查證，另有一條動態鍵值待確認。 |
| D | 1 條嚴格解析路徑。列舉擴充保留例外位置及重播輸入。 |
| E | 三組版本選擇共 10 條路徑。6 條待確認來自未索引部署與未映射 SDK。停用模型可取得相同固定分析。 |
| F–H | 驗證送件回應遺失、重啟續查、跨租戶、即時撤權、結果版本綁定、失敗與未核准 CI。 |
| BH-13 | `string` 相容、`boolean` 不相容，均附提供端及消費端型別來源。列舉重播涵蓋接受、拒絕與來源僅宣告字串。 |

本機分項量測的完整輸出在 `local/bh-10-*/`。案例 C 的 Python 查詢階段約 1,360 毫秒，包含連線、授權與查詢。Java 解析及型別辨識約 35 毫秒，Python 證據整理約 31 毫秒。

## 跨服務歷史版本

接上 Dogstack `6100d7a` 的版本集合介面與 V6 migration 後，Bloodhound 把解析出的完整快照參照交給 `graph(versions=...)`。回歸案例先發布已移除欄位的提供端新版，再固定舊版反查兩個並存的消費端版本。舊版消費端保留原有影響及證據行號，新版消費端正確排除。以提供端最新正式快照查詢時，報告顯示欄位未索引。

| 命令 | 牆鐘時間 | 結果 |
|---|---:|---|
| `python3 -B -m unittest discover -s tests -p 'test_p3_cli.py' -v` | 2.84 秒 | 2 項通過，涵蓋歷史版本、並存快照及選定範圍。 |
| `python3 -B fixtures/bh-10/verify.py` | 17.63 秒 | A–H 及型別重播再次通過。A–E 的 26 條路徑漏報與未預期均為 0。 |
