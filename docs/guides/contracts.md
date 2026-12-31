# 準備 SAP 契約與映射

[English](../en/guides/contracts.md) | 繁體中文

[設定參考](configuration.md) · [判定規則](../architecture/overview.md#逐跳追查) · [轉接器](../../adapters/README.zh-TW.md)

寫給維護 `sources` 檔的人。HTTP 服務由 [CI 索引](../examples/ci/README.zh-TW.md)自動提供，SAP RFC 與無法自動解析的 SDK 呼叫才需要手動補充。

`sources` 是專案所有讀者都獲准讀取的資料，包含可提供給已啟用 AI 的節錄。不得將它當成繞過 Raggle 的快照匯入方式。只放離線 RFC 契約、已審核的私有對照，或獨立的合成案例。Raggle 已提供的 HTTP 操作無須在此重複宣告。

## 檔案格式

以下範例將一個 SAP 輸出欄位對應到由 Raggle 提供的 HTTP 操作。消費端的 `version` 應替換為該操作實際的完整 Git SHA。完整合成格式見 [catalog.json](../../fixtures/go-demo/catalog.json)。

```json
{
  "operations": [{
    "id": "erp-demo:SD:Z_DEMO_ORDER", "service": "erp-demo", "protocol": "sap",
    "module": "SD", "name": "Z_DEMO_ORDER", "version": "2026.12",
    "environment": "demo", "start": "2026-12-01T00:00:00+08:00",
    "fields": [{"direction":"output","path":"ORDER.AMOUNT","type":"decimal"}]
  }],
  "edges": [{
    "from":"erp-demo:SD:Z_DEMO_ORDER", "upstream":"2026.12",
    "to":"demo-orders:GET /orders/{id}", "version":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "direction":"output", "field":"ORDER.AMOUNT", "target":"amount",
    "use":"forward", "file":"OrderClient.java", "line":42
  }],
  "gaps":[]
}
```

## 欄位規則

- 操作的 `id` 需能區分不同系統，搭配 `version` 唯一。`protocol` 為 `sap`、`http` 或 `ui`。`start` 含起點，`end` 不含終點。省略區間代表持續有效。`candidate:true` 需指定才選入。靜態與 Raggle 來源使用不同服務名稱。
- `direction` 支援 `input`、`output`、`changing`、`tables`。使用 `ITEMS[].PRICE` 這類能辨識結構的欄位路徑。`upstream` 指提供端版本，未指定代表經核對可適用於全部提供端版本。每一條映射都要明列消費端版本。
- `forward` 傳遞到 `target`，整包透傳以 `field` 和 `target` 均為 `*` 表示。`derive` 表示衍生值，`request` 表示後續輸入參數。`display`、`branch`、`validate` 表示顯示、條件或驗證。只有 `read` 或 `unknown` 時不確定實際效果。
- `strict` 搭配 `accepts` 表示可接受的值或型別。`field:"*"` 與 `strict` 表示拒絕未知欄位。`ignore`、`tolerant` 只有在已核對解析相容、未使用且未傳遞時才可宣告 `complete:true`。`group` 標記同一版操作內共同使用的欄位。`risk` 可記錄有證據的語意變更風險。
- `gaps` 為字串陣列，畫面照原文顯示。可另附同序的 `gapCodes`，提供[句子代碼](api.md#句子代碼)。
- 證據需具備 `file`，另有正整數 `line` 或非空 `symbol`。`excerpt` 為選用。缺少可核對位置時仍可傳遞已知映射，結果列為待確認。

架構探索也使用同一份對照，每筆關聯都視為消費端直接呼叫提供端。缺少 `file`，或 `line`、`symbol` 皆無時，畫面列為推論。

## 更新契約檔

1. 在隔離副本以新檔啟動，確認目錄沒有新的資料缺口。
2. 將新檔寫入同目錄的暫存名稱，再更名覆蓋。下一次請求就會採用，不必重啟。
3. 抽查一份既有報告仍可開啟。

既有報告每次開啟都會依原版本重新分析。改寫或移除報告用到的操作、映射或行號，該報告會回傳 404。新增版本時保留舊版項目，以 `start`、`end` 區分生效時間。
