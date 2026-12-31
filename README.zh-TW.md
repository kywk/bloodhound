![Bloodhound 追蹤金額欄位變更的下游影響，列出有影響、待確認和已排除的路徑。](docs/assets/brand/hero.png)

# Bloodhound

Bloodhound 從 HTTP API 或 SAP RFC 的欄位變更出發，逐跳找出受影響的服務、API 與畫面，每個結論都附版本、理由和來源。

[English](README.md) | 繁體中文

## 為什麼需要

欄位改名、換型別或改變計算方式時，呼叫關係只能說明誰用到這支 API，無法說明誰會出錯。金額從未稅改為含稅，型別完全沒變，下游卻可能重複課稅。

Bloodhound 適合維護多個後端與前端服務、需要在上線前評估欄位異動並通知下游的團隊。

## 如何解決

```mermaid
flowchart LR
    S["服務索引與 SAP 契約"] --> B["Bloodhound"]
    C["欄位變更"] --> B
    B --> R["有影響、待確認、已排除的路徑，附證據"]
```

- **影響分析**　沿欄位的改名、計算、顯示與驗證往下追，把每條路徑列為有影響、待確認或已排除。證據不足時列為待確認，不會當作沒有影響。
- **架構探索**　以呼叫圖或清單查詢誰呼叫誰，並可從任一上游操作建立變更案。
- **版本與讀權**　依實際部署版本分析。每次開啟報告都重新核對讀權與證據。
- **AI 判讀（選用）**　可接 LLM、外部 A2A Agent 或 Corgi 說明影響並建議驗證步驟，不會更改判定。

服務索引由各服務的 CI 產生，目前支援 Nuxt／Vue 與 Spring Java。

## 快速開始

需要 Go 1.26 以上，首次執行會下載相依套件。示範模式使用合成資料並略過登入，僅供本機使用。

```sh
git clone https://github.com/kywk/bloodhound.git
cd bloodhound
go run . -demo -data .local/reports
```

1. 開啟[工作台](http://127.0.0.1:8765)，按「開始分析」。應看到 7 條路徑：4 條有影響、2 條待確認、1 條已排除。
2. 開啟[架構探索](http://127.0.0.1:8765/explore.html)，搜尋 `orders` 並選取 `GET /orders/{id}`。應看到 8 個節點、7 條關係。

介面預設為繁體中文，可在右上選單切換為 English。

## 文件

| 目標 | 文件 |
|---|---|
| 建案與閱讀報告 | [使用指南](docs/guides/user-guide.md) |
| 部署到主機 | [部署設定指南](docs/guides/deployment.md) |
| 為前後端服務建立索引 | [服務索引](docs/examples/ci/README.zh-TW.md) |
| 串接 API 或 Agent | [HTTP API](docs/guides/api.md)、[Agent 工具](docs/guides/agents.md) |
| 其他主題 | [文件索引](docs/README.zh-TW.md) |

## 狀態、參與與授權

專案仍在早期階段。功能以合成資料驗收，正式站點須自行完成[站點驗收](docs/guides/acceptance.md)。進度見[任務表](docs/tracking/tasks.md)。

歡迎透過 [Issues](https://github.com/kywk/bloodhound/issues) 回報問題。修改程式前請先讀[開發指南](docs/guides/development.md)，範例與測試只能使用合成資料。

Copyright 2026 yu-zhi.chen。以 [Apache License 2.0](LICENSE) 授權，散布時請保留 [NOTICE](NOTICE)。
