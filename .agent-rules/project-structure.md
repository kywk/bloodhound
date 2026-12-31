# 連動檔案與隱性約束

元件責任見[執行中的元件](../docs/architecture/overview.md#執行中的元件)。

| 變更 | 一起核對 |
|---|---|
| 逐跳判定與報告 | `internal/impact/`、`internal/site/server.go`、`web/report*.js`、`web/paths.js` 與 [API](../docs/guides/api.md) |
| 走訪規則 | `internal/site/walk.go` 與 `web/graph-model.js` 各有一份，須同時修改 |
| 判定、種類或方向的名稱 | 代碼以 `web/terms.js` 為唯一來源，文字在 `web/locales/*/common.json`，另核對 [DESIGN.md](../DESIGN.md#固定文案) |
| 伺服器句子 | 各套件的 `messages.go` 或 `adapters/gaps.py`、`tests/server-messages.json`、`web/locales/*/server.json` 與 `site/demo-api.js` 的 `MESSAGES` |
| 介面文字或語言 | `web/locales/` 各語言同步，新語言另加 `manifest.json` 與兩頁的 `data-locales`。官網在 `site/locales/` |
| 有英文版的文件 | `README.md` 與 `README.zh-TW.md` 同步，`docs/en/` 與 `docs/` 同路徑檔案同步，`docs/en/GLOSSARY.md` 對應根目錄詞彙表。[check_docs.py](../ci/check_docs.py) 只比對結構，內容須人工核對 |
| 示範資料或轉接器 | `fixtures/`、`adapters/`、`tests/` 與 [release.py](../ci/release.py) 的打包清單 |
| 新增 `tests/*.mjs` | 逐一列入 [check.sh](../ci/check.sh)。`graph_walk.mjs` 是量測程式，由 Go 測試另行比對 |

以下約束從單一檔案不易看出：

- `readSource` 的結果由多個請求共用。篩選或改寫前先複製。
- API 回應維持 `no-store`，只對同源頁面壓縮，避免外站從回應大小猜測內容。
- CSP 限同源。圖示、箭頭圖片和樣式都由 `web/` 提供，不用行內樣式、`data:` 圖片或 CDN。
- 網頁以 `/v/<內容雜湊>/` 載入腳本與樣式。模組間用相對路徑，才會留在同一版。HTML 內的資源寫 `/檔名`，由伺服器改寫。
- 網頁模組放在 `web/` 根層，`check.sh` 才會檢查語法。新模組同步加入 HTML 的 `modulepreload`。
