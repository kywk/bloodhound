# Corgi 背景判讀

> 註：本文件中 Dogstack v1 快照（DS-01 契約）、`SnapshotIndex` 與直接讀快照 JSON 的描述，將被 Dogstack ADR 0001（`~/workspace/dogstack/docs/adr/0001-rebuild-on-postgresql-entity-relation-model.md`）取代；改寫計畫見 [P3](../tracking/tasks.md#配合-dogstack-重建p3)。

報告後端依 Corgi HTTP v1 的消費端契約送件。讀者先取得固定報告，再在指定路徑按「產生 AI 判讀」。送件後可用同一報告網址查看進度及結果，伺服器重啟後仍可繼續追蹤。

## 站點設定

將設定、授權、快照、SQLite 資料庫及宿主結果存放於部署端私有目錄。本機試點放在儲存庫的 `local/` 或 `.local/`。用下列方式啟動，`--deployments` 可照[網站指南](web-report.md)另行配置。

```sh
export PYTHONPATH="$DOGSTACK_CHECKOUT${PYTHONPATH:+:$PYTHONPATH}"
python3 -B -m bloodhound_report --scope local/site/scope.json \
  --background-config local/site/background.json
```

`background.json` 的檔案路徑以設定檔所在目錄為基準。範例中的身分與網域均為合成值。Gateway URL 可含部署前綴，路徑中的 `/v1` 由客戶端加上。Project key 由個別的環境變數交給後端。

```json
{
  "enabled": true,
  "site_origin": "https://reports.example.invalid",
  "gateway_url": "https://gateway.example.invalid/corgi",
  "database": "jobs.sqlite3",
  "access_file": "access.json",
  "result_directory": "results",
  "tenants": {
    "tenant-a": {
      "project_id": "test-project-a",
      "workspace_id": "qa",
      "project_key_env": "BH10_KEY_A",
      "agent_id": "bloodhound-explain-v1",
      "agent_revision": 1,
      "assignment_revision": 1,
      "skill_id": "bloodhound.explain",
      "skill_version": "1.0.0",
      "ci_user_id": null
    }
  }
}
```

站點反向代理驗證登入後，清除用戶端送來的授權標頭，注入對應讀者的站點 Bearer，並隔離 Bloodhound 的迴路後端。站點 Bearer 對應 `access.json` 的 SHA-256 記錄。Gateway 請求使用 Project key 與站點已驗證的 `user_id`。站點手動登入來源、讀者 ID 的穩定對應及 Bearer 輪替由部署方核對。將 `enabled` 設為 `false` 可停用送件與 AI 顯示，既有網址仍可依目前讀權查看固定報告。

### 快照與讀者權限

`access.json` 由站點原子替換，送件、查詢與呈現會讀取目前版本。

| 欄位 | 內容 |
|---|---|
| `snapshots` | 陣列。每筆填 `id`、`commit`、`content_digest`、`owner` 租戶及獲准的 `shared_with` 租戶陣列。未索引快照的提交及摘要均填 `null`。 |
| `readers` | 陣列。每筆填 `tenant_id`、`user_id`、`kind`（`manual` 或 `ci`）、`token_sha256`、`snapshots` 陣列，以及選填的 `grants` 路徑。 |
| `readers[].snapshots` | 讀者獲准的版本，每筆填 `id`、`commit`、`content_digest`。讀者可用範圍取租戶可見版本與個人讀權的交集。 |
| `readers[].grants` | 相對於 `access.json` 的節錄檔，沿用[證據節錄格式](web-report.md#本機模型判讀)。模型可讀節錄須同時符合該報告選定的路徑與版本。 |

公開重播使用兩個合成租戶。兩者共用同版 skill 與由擁有者核准的 `catalog@1.0.0`，快照的提交和摘要由[重播程式](../../tests/test_background.py)從 Dogstack 快照取得。

| 租戶 | Project / Workspace | Agent / 配置版本 | 快照 |
|---|---|---|---|
| `tenant-a` | `test-project-a` / `qa` | `bloodhound-explain-v1`，目錄與分配各為 1 | 共讀目錄。摘要 1.0.0、2.0.0 保留在租戶 A。 |
| `tenant-b` | `test-project-b` / `qa` | `bloodhound-explain-v1`，目錄與分配各為 1 | 共讀目錄。搜尋 1.0.0 保留在租戶 B。 |

合成設定兩邊的 `ci_user_id` 均為 `null`。正式 CI 身分屬站點核准事項。核准前以[分析 CLI](cli.md)執行擷取與固定反查。有網站讀權的 `ci` 讀者也可查看固定分析。核准後，站點需將對應的獨立 CI 主體登記為 `kind: ci`，並在該租戶明列其 `ci_user_id`。

## Agent 輸入與宿主結果

後端呼叫 `POST /v1/tasks`，本體只含 `workspace_id`、`agent_id`、`input` 和 `idempotency_key`。每份固定報告的每條路徑共用一筆送件紀錄。回應遺失或暫時失敗時，以相同請求重送。取得 `task_id` 後，後端以原使用者呼叫 `GET /v1/tasks/{id}`。明確拒絕、失敗及取消會留存狀態。

Bloodhound 的 `input` 使用 `schema_version: 1`，包含 `report_id`、`input_digest`、`path`、`change` 及 `evidence`。`path` 包含路徑 ID 和固定判定。`change` 擷取適用的 `kind`、`direction`、`field` 和 `value`。`evidence` 最多包含八筆 `{id, excerpt}`。

`bloodhound.explain` 1.0.0 依送入的變更、固定判定及節錄說明該路徑，引用實際收到的證據 ID，並提出一至五項可執行的驗證建議。每則說明或建議都附上至少一筆當次證據 ID。宿主將 `excerpt` 當作待判讀資料，模型輸出依[本機判讀 JSON 格式](web-report.md#本機模型判讀)回傳。

宿主將結果原子寫入 `result_directory/<tenant_id>/<sha256(result_ref)>.json`。檔名使用參照本身 ASCII 位元組的 SHA-256 十六進位值，參照使用 Corgi 識別碼格式。檔案上限為 64 KiB。下列值由該次任務原樣回填，`output` 內的 ID 使用 `input.evidence`。

```json
{
  "schema_version": 1,
  "task_id": "task-example",
  "report_id": "<input.report_id>",
  "path_id": "<input.path.id>",
  "input_digest": "<input.input_digest>",
  "output": {
    "explanation": {"text": "說明欄位如何影響消費端。", "evidence_ids": ["<input.evidence[0].id>"]},
    "verification": [{"text": "比較移除欄位前後的回應。", "evidence_ids": ["<input.evidence[0].id>"]}]
  }
}
```

宿主完成寫入後，以原任務的成功回應附上 `result_ref`。報告後端核對任務所屬 Project、Workspace、使用者及可用的 Agent ID，再比對結果的任務、報告、路徑與輸入摘要；節錄權限及文字也須仍符合送件版本。撤銷節錄讀權會隱藏判讀。撤銷報告內任一快照版本權限後，原網址回 404，讀者可用目前的讀權重新查詢。

## 待站點驗收

- 確認正式 Project、Workspace、消費端 key 所屬 Project、Agent 啟用狀態、目錄與分配版本，以及 skill 發布與模型就緒。以原使用者呼叫 `GET /v1/agents?workspace_id=…` 核對可見 Agent。目錄版本、分配版本與 skill 由部署方交叉核對。
- 由知識擁有者核准版本化共讀清單及讀者節錄。重播兩個租戶、同租戶另一使用者、撤權，以及新版本報告與晚到舊結果。私有輸入與驗收證據保存在站點。
- 確認手動登入、原使用者傳遞、反向代理與迴路服務的隔離，以及 CI 專用身分的核准。以正式宿主驗證成功、拒絕、失敗、取消和重啟後的結果對帳。
- 確認持久化目錄、宿主結果寫入與存取權，以及目標主機的 Java、Python、SQLite 和 Dogstack 版本。PM 執行完整整合與目標主機量測。公開重播見 [BH-10 fixtures](../../fixtures/bh-10/README.md)。
