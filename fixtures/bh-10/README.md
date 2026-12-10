# BH-08～10 公開合成重播

在儲存庫根目錄執行。使用 macOS 或 Linux、Python 3.12、JDK 21、Dogstack 套件及本機 PostgreSQL。先將 `BLOODHOUND_TEST_DSN` 設為可建立拋棄式資料庫及角色的管理連線。

```sh
export PYTHONPATH="$HOME/workspace/dogstack${PYTHONPATH:+:$PYTHONPATH}"
python3 -B fixtures/bh-10/verify.py
```

重播使用 [BH-01 Java 原始碼與人工標記](../bh-01/README.md)。程式先將同一批 Java 原始碼整理成 Dogstack 快照，匯入拋棄式 PostgreSQL 資料庫，再經 Dogstack client 重播 A–H 及欄位型別案例。F–H 以記憶體中的 HTTP 請求執行實際報告處理器，Corgi 回應由公開合成替身提供。驗收涵蓋重送、重啟、兩租戶、撤權、舊版結果、失敗與未核准 CI。完整整合與部署依賴見[站點驗收](../../docs/guides/gateway.md#待站點驗收)。

結果輸出至 `local/bh-10-*/`。

| 檔案 | 內容 |
|---|---|
| `replay.json` | A–E 人工預期來源、實際逐路徑證據 ID 和位置、漏報、未預期及待確認。F–H 包含預期與實際狀態及引用。 |
| `java-replay.txt` | Java 執行期 A–E 行為重播，D 含嚴格列舉例外的對照。 |
| `measurements.json` | Java 檔案和擷取設定摘要、Dogstack 快照摘要、查詢輸入、JDK/Javac、Python、PostgreSQL、SQLite 及 Dogstack 契約版本指紋。 |

### 量測口徑

每個項目使用一個新程序，留存整個程序的牆鐘時間與峰值 RSS，並記錄可獨立計時的階段。Java 啟動使用相同 source launcher，在讀取 fixture AST 前離開。Java 解析使用相同 launcher，另記 `JavacTask.parse` 與 `analyze` 的合計時間。Java 解析程序的峰值含 launcher、解析及 AST 輸出轉換。

Python 證據整理從固定 AST 產生驗證過的 Dogstack 快照。多跳查詢經 Dogstack client 讀取已正式化的快照重播 C。報告證據整理從 C 的固定結果建立逐跳引用及授權節錄封包。各階段時間排除輸入檔讀取與 JSON 輸出，查詢階段計入資料庫連線、授權與查詢，完整牆鐘時間含程序啟動及讀寫。峰值 RSS 以位元組記錄，各程序獨立解讀。

Dogstack checkout 的 migrations 由重播程式套用。若套件已安裝在環境中，請以 `BLOODHOUND_DOGSTACK_ROOT=~/workspace/dogstack` 指定含 migrations 的 checkout。
