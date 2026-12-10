# Bloodhound 網頁報告

> 註：本文件中 Dogstack v1 快照（DS-01 契約）、`SnapshotIndex` 與直接讀快照 JSON 的描述，將被 Dogstack ADR 0001（`~/workspace/dogstack/docs/adr/0001-rebuild-on-postgresql-entity-relation-model.md`）取代；改寫計畫見 [P3](../tracking/tasks.md#配合-dogstack-重建p3)。

從儲存庫根目錄以 Python 3.10 以上啟動。執行環境須能匯入 Bloodhound 的 `bloodhound.analysis` 和 Dogstack 的 `dogstack.snapshot`。兩者在另外的工作目錄時，將其根目錄加入 `PYTHONPATH`。

## 重播公開合成案例

使用 JDK 17 以上啟動合成資料模式，再開啟 [網頁報告](http://127.0.0.1:8765/)。

```sh
python3 -B -m bloodhound_report --demo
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

```sh
python3 -B -m bloodhound_report --scope scope.json
```

`scope.json` 與分析 CLI 共用格式。鍵是表單使用的快照識別碼，值是 Dogstack v1 快照 JSON 的路徑。相對路徑從設定檔所在目錄解析。`null` 表示選入範圍但缺少索引。

```json
{
  "catalog@1.0.0": "snapshots/catalog.json",
  "summary@1.0.0": "snapshots/summary.json",
  "archive@1.0.0": null
}
```

加上 `--deployments deploy.json` 即可使用部署環境與時間查詢。JSON 使用陣列，每筆含 `environment`、含時區的 `from`、選填的 `until` 及 `snapshots` 清單。時間區間包含起點，止於結束時間之前。同時間重疊的紀錄會合併其快照識別碼，保留平行版本。每個識別碼都須列於 `scope.json`。

網頁伺服器監聽本機迴路位址。單一讀者模式使用部署方預先授權的範圍，站點模式依登入讀者篩選快照。`SnapshotAdapter` 以可讀範圍呼叫 `bloodhound.analysis.analyze`，由引擎提供路徑、判定與涵蓋率。

## 站點背景 AI 判讀

依[背景判讀指南](gateway.md)設定站點身分、版本權限及 Corgi Gateway。讀者產生固定報告後，可在路徑下送件並使用同一個報告網址查閱最新狀態。

## 本機模型判讀

```sh
python3 -B -m bloodhound_report --scope scope.json \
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

匯入分析引擎與 Dogstack 契約後，第一個指令會一起執行真實引擎的 A–E 合成重播。模型測試使用本機替身，驗證逐路徑授權、版本綁定、無效引用與模型失敗。

包含背景判讀的公開 A–H 局部驗收與量測指令見 [BH-10 fixtures](../../fixtures/bh-10/README.md)。
