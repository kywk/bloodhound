# Bloodhound

**影響分析**從 HTTP API 或 SAP RFC 的欄位變更出發，逐跳列出有影響、已排除與待確認的路徑，附版本、理由和來源。**架構探索**用呼叫圖回答誰呼叫誰。呼叫關係本身不足以判定影響。

## 試跑合成案例

使用 Go 1.26 以上，在 `~/workspace/` 下的隔離副本根目錄執行。首次需下載 Go 相依套件。示範模式略過登入、停用對外判讀，僅供本機使用，資料目錄須與正式站點分開。

```sh
umask 077
mkdir -p .local/tmp .local/cache .local/deps
export TMPDIR="$PWD/.local/tmp" GOCACHE="$PWD/.local/cache" GOPATH="$PWD/.local/deps"
export XDG_CACHE_HOME="$PWD/.local/cache" PLAYWRIGHT_BROWSERS_PATH="$PWD/.local/browsers"
go run . -demo -data "$PWD/.local/reports"
```

- [工作台](http://127.0.0.1:8765)　直接按「開始分析」。金額從未稅改為含稅，應看到 7 條路徑，其中 4 條有影響、2 條待確認、1 條已排除。發票路徑預設展開，提示重複課稅風險。按「待確認」數字可直接查看兩條待查路徑。「複製摘要」產生可貼到通知的文字，「帶入變更案」以同一範圍重新編輯。
  `Ctrl K` 或 `⌘ K` 選擇操作，`Ctrl Enter` 或 `⌘ Enter` 送出。
- [架構探索](http://127.0.0.1:8765/explore.html)　按 `Ctrl K` 或 `⌘ K` 搜尋 `orders`，選取 `GET /orders/{id}`。應有 8 個節點、7 條關係。可從明細帶入同版操作建立變更案。

報告連結會重新核對原建案者、版本和證據。正式站點須設定[身分代理](docs/guides/site.md#站點身分與設定)，移除 `-demo` 並改用 `-site`。

## 驗證變更

同一隔離副本、相同環境變數下執行 `sh ci/check.sh`。需要[驗收工具](.agent-rules/tech-stack.md)。瀏覽器重播另需 Playwright 與 Chromium，保留示範程序並在另一個終端套用上方環境變數，依[驗收命令](.agent-rules/verification.md)執行。

## 接入與開發

| 目標 | 入口 |
|---|---|
| 理解產品與驗收案例 | [規格](docs/requirements/spec.md) · [設計](DESIGN.md) · [架構](docs/architecture/overview.md) · [開發規範](AGENTS.md) |
| 為前後端服務建索引 | [服務 CI/CD](docs/examples/ci/README.md) · [Raggle 與 CodeGraph](adapters/README.md) |
| 部署 Bloodhound | [發布](ci/README.md) · [登入、SAP 與 API](docs/guides/site.md) · [AI 判讀](docs/guides/providers.md) · [站點驗收](docs/guides/acceptance.md) |

## 授權

Copyright 2026 yu-zhi.chen。以 [Apache License 2.0](LICENSE) 授權，散布時請保留 [NOTICE](NOTICE)。
