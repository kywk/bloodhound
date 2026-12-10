# Bloodhound P3 PostgreSQL 驗收

使用 JDK 21.0.9、Python 3.12.16、PostgreSQL 16.16 與 Dogstack snapshot-v2。測試透過獨立的合成資料庫與登入角色執行，結束後清理。

## 重播命令

在 Bloodhound 根目錄執行。設定 `BLOODHOUND_TEST_DSN` 為本機 PostgreSQL 測試管理連線，並使用已安裝 Dogstack 相依套件的 Python 環境。

```sh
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

Dogstack 的跨服務圖形查詢目前使用最新正式快照判斷跨服務端點。此次重播已驗證同一服務的並存版本與現行合成案例，跨服務端點僅存在歷史快照的情境待 Dogstack 的版本集合介面接通後驗證。
