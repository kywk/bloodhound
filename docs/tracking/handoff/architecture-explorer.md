# 架構探索開工交接

[規格](../../requirements/architecture-explorer.md) · [設計](../../architecture/architecture-explorer.md) · [任務分工](../architecture-explorer.md)

## 目前狀態

- 日期為 2026-12-25。需求與設計已定案，尚未撰寫功能程式。
- 分支為 `feature/architecture-explorer`，從 `main` 的 `81598e5` 建立，工作樹位於 `~/workspace/worktrees/bloodhound/architecture-explorer`。分支未推送。
- 建立分支時執行 `sh ci/check.sh`，全部通過。此後只新增與修改文件。
- 下一步是第一批，BH-24 至 BH-27。完成後停下回報，由使用者確認再進第二批。

## 已定案，不必再問

1. 三批交付，第三批為選配，未經確認不得開工。
2. 內部方法只給 `source_users`，見 [ADR 0009](../../adr/0009-internal-call-visibility.md)。
3. 獨立深色頁面、3D 圖加清單，以原生 Canvas 實作且不加前端套件，見 [ADR 0008](../../adr/0008-architecture-explorer.md)。
4. 瀏覽器在本機走訪，內部圖展開時才查。
5. 測試沿用三個既有接縫，見[測試決策](../../requirements/architecture-explorer.md#測試決策)。

## 開工順序

1. 讀 [AGENTS.md](../../../AGENTS.md)、規格、設計、任務分工。寫網站前載入可用的前端設計與現代網頁技能。
2. 在上述工作樹確認分支與乾淨狀態，依 [README](../../../README.md#試跑合成案例) 設定快取變數。
3. 先做 BH-24，或在取得使用者同意派工時，將 BH-24 與 BH-25 平行分派，再做 BH-26 與 BH-27。
4. 每項任務先寫會失敗的接縫測試，再實作、驗收、更新任務表並提交。

## 容易出錯之處

| 事實 | 影響 |
|---|---|
| `Edge.From` 是提供端，`Edge.To` 是消費端 | 呼叫方向相反，只在 Go 轉換一次。 |
| `Edge.Upstream` 可為空 | 要連到所有選取的提供端版本。 |
| Raggle `supplies` 是欄位供給 | 兩端不互相呼叫，不能畫線。 |
| `knowledge.read` 會移除同位置的通用邊 | 要轉移 `call` 標記，但不能增加邊數。 |
| `checkEvidence` 會重算並逐位元比對報告 | `relation` 不得進入 `Result`，否則舊報告會無法開啟。 |
| CodeGraph 的 Spring route 不含類別路由前綴 | 以 Raggle 操作證據的行號找入口。 |
| 部分操作只有 OpenAPI 證據 | 沒有行號，內部圖應為 `unavailable`。 |
| Nuxt 擷取的操作可能以 `call-scan` 為證據 | 那是呼叫端位置，不能當入口。 |
| CSP 只允許同源資源 | 不可使用行內腳本、行內樣式屬性或 CDN。 |
| `ci/release.py` 以固定清單打包 | 新增的轉接器與示範檔須列入，網站檔案由 Go 內嵌。 |
| `ci/check.sh` 只檢查 `web/*.js` | 模組放在 `web/` 根層，不要建子目錄。 |

CodeGraph 的行為以 1.6.7 對合成 Spring、Vue 與 TypeScript 來源實測。Raggle 的證據與關聯格式取自其公開合成快照。升級版本時須重驗。

## 驗證

`ci/check.sh` 依序執行，耗時較長。開發期間可將互不相依的部分同時執行，提交前仍須全部通過。

```sh
go vet ./... && go test -race -count=1 ./... &
python3 -B -m unittest discover -s adapters -p 'test_*.py' &
python3 -B -m unittest discover -s tests -p 'test_*.py' &
python3 -B ci/check_docs.py &
wait
```

上例的 `wait` 不會回報各項失敗，須逐一檢查輸出。每批交付前執行完整的 `sh ci/check.sh`。瀏覽器、資料庫與程式包驗收見[成果驗收](../../../.agent-rules/verification.md)。

## 需要使用者決定時

遇到下列情況才停下詢問，其他依設計採合理預設並記錄。

- 必須改變契約、授權範圍或既有影響分析的結果。
- 需要新增執行期套件。
- 需要推送、建立 PR、部署或使用真實資料。
- 實測顯示 3D 圖在降低上限後仍不可用。
