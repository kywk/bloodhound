![Bloodhound 追蹤金額欄位變更的下游影響，列出 4 條有影響、2 條待確認和 1 條已排除的路徑。](docs/assets/brand/hero.png)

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

報告連結會重新核對原建案者、版本和證據。正式站點須由反向代理處理登入，見[部署設定指南](docs/guides/deployment.md)。

## 下一步

| 目標 | 文件 |
|---|---|
| 學會建案與閱讀報告 | [使用指南](docs/guides/user-guide.md) |
| 部署到主機 | [部署設定指南](docs/guides/deployment.md) |
| 為前後端服務建立索引 | [服務索引](docs/examples/ci/README.md) |
| 修改程式 | [開發指南](docs/guides/development.md) |
| 其他主題 | [文件索引](docs/README.md) |

在同一隔離副本執行 `sh ci/check.sh`，可驗證目前的程式。工具需求見[技術選型](.agent-rules/tech-stack.md)。

## 授權

Copyright 2026 yu-zhi.chen。以 [Apache License 2.0](LICENSE) 授權，散布時請保留 [NOTICE](NOTICE)。
