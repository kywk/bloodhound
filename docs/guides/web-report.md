# Bloodhound 網頁報告

從儲存庫根目錄以 Python 3.12 及 Dogstack Python 套件啟動。

## 重播公開合成案例

將合成快照匯入 PostgreSQL，設定 `BLOODHOUND_DEMO_DSN` 為已登記的合成讀者連線。啟動合成模式後開啟 [網頁報告](http://127.0.0.1:8765/)。

```sh
python3 -B -m bloodhound_report --demo
```

也可在本機用[驗收資料庫設定](../../fixtures/bh-10/README.md)建立拋棄式資料庫，並在關閉站點後清理。

```sh
PYTHONPATH="tests:${PYTHONPATH:+$PYTHONPATH}" python3 -B - <<'PYTHON'
import os
import sys
from bloodhound_report.__main__ import main
from dogstack_replay import public_database

with public_database() as (adapter, *_):
    os.environ["BLOODHOUND_DEMO_DSN"] = adapter.dsn
    sys.argv = ["bloodhound_report", "--demo"]
    main()
PYTHON
```

表單預填案例 B。按「產生影響報告」後，展開「快照範圍」可查閱固定提交與內容摘要。每個消費端操作下會逐條列出路徑、判定、逐跳來源和停止原因。操作名稱有多個符合項目時，選擇候選操作後重新查詢。

| 案例 | 在表單調整的欄位 | 可核對的結果 |
|---|---|---|
| A | 快照清單留 `catalog@1.0.0, summary@1.0.0, search@1.0.0` | 摘要的 `region` 和搜尋的 `query.location` 各有一條路徑。 |
| B | 使用預填值 | 兩條有影響路徑，另有標題投影排除及動態鍵值待確認。 |
| C | 在 B 的清單加入 `entry@1.0.0, relay@2.0.0` | 入口操作有兩條路徑，並保留回呼造成的停止原因。 |
| D | 快照留 `catalog@1.0.0, sdk-title@1.0.0`，選「新增列舉值」，欄位填 `availability`，列舉填 `BACKORDERED` | 報告顯示嚴格解析位置、例外與重播輸入。可將 [D 的完整重播回應](../../fixtures/bh-01/README.md#d-失敗輸入) 填入表單。 |
| E | 選「部署環境與時間」，環境填 `demo-parallel`，時間填 `2026-11-30T16:00:00+08:00` | 摘要平行版本分別判定，SDK 映射與未索引快照保留缺口。 |

## 使用部署方的快照

使用站點的已驗證 Corgi 授權執行查詢。

```sh
python3 -B -m bloodhound_report --background-config local/site/background.json
```

表單的選定快照範圍接受服務名稱或 `service@commit`。部署查詢依站點 `services` 清單、Dogstack 中可讀的部署紀錄及所選環境時間解析，並保留同時生效的版本與尚待正式化的快照。

## 站點背景 AI 判讀

依[背景判讀指南](gateway.md)設定站點身分、版本權限及 Corgi Gateway。讀者產生固定報告後，可在路徑下送件並使用同一個報告網址查閱最新狀態。

## 本機模型判讀

```sh
python3 -B -m bloodhound_report --demo \
  --grants grants.json --model-command 'python3 local_model_provider.py'
```

`grants.json` 是部署方核准交給該模型的節錄陣列。每筆包括 `snapshot`、`commit`、`content_digest`、`file`、來源的 `line` 和／或 `symbol`，以及 `excerpt`。識別欄位須與報告來源相同。每筆上限為 1,200 字元與 12 行。未指定授權檔時，模型可用的節錄集合為空。

讀者先產生固定分析，再於個別路徑按「產生 AI 判讀」。模型命令從 stdin 讀取單一 JSON，包含路徑識別碼與固定判定、變更種類與欄位資訊，以及該路徑最多八筆授權節錄 `{ "id": "...", "excerpt": "..." }`。模型命令將節錄當作待判讀的資料，並依據當次提供的證據回覆。stdout 回傳下列格式，填入實際收到的證據識別碼。

```json
{
  "explanation": {"text": "說明欄位如何影響消費端。", "evidence_ids": ["e-…"]},
  "verification": [{"text": "提出可重播的驗證方式。", "evidence_ids": ["e-…"]}]
}
```

每則說明與驗證建議都須引用本次節錄，通過檢查後即可點回報告來源。AI 判讀附於原路徑下方。本機單一讀者模式省略 `--model-command` 即停用 AI。模型無法啟動、逾時、缺少授權證據或引用無效時，頁面會顯示狀態並保留固定分析。`--model-timeout` 預設為 5 秒。

## 驗證

```sh
python3 -B -m unittest discover -s tests -p test_web_report.py -v
sh fixtures/bh-01/verify.sh
```

設定 `BLOODHOUND_TEST_DSN` 後，第一個指令會以 PostgreSQL 執行 A–E 合成重播。模型測試使用本機替身，驗證逐路徑授權、版本綁定、無效引用與模型失敗。

包含背景判讀的公開 A–H 局部驗收與量測指令見 [BH-10 fixtures](../../fixtures/bh-10/README.md)。
