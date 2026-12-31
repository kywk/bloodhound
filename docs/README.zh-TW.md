# 文件索引

[English](README.md) | 繁體中文

## 依工作選擇

| 你要做的事 | 文件 |
|---|---|
| 試用 | [README](../README.zh-TW.md#快速開始) |
| 分析變更、閱讀報告、探索呼叫關係 | [使用指南](guides/user-guide.md) |
| 部署到主機 | [部署設定指南](guides/deployment.md) → [站點驗收](guides/acceptance.md) |
| 查設定欄位、環境變數與上限 | [設定參考](guides/configuration.md) |
| 日常維運、備份、排解問題、升級 | [維運手冊](guides/operations.md) |
| 補充 SAP 契約與 SDK 對照 | [契約與映射](guides/contracts.md) |
| 為前後端服務建立索引 | [服務索引](examples/ci/README.zh-TW.md)、[Raggle 轉接器](../adapters/README.zh-TW.md) |
| 開啟 AI 判讀 | [判讀管道](guides/providers.md) |
| 讓 Agent 查詢 | [Agent 工具](guides/agents.md) |
| 串接 API | [HTTP API](guides/api.md) |
| 修改程式 | [開發指南](guides/development.md)、[開發規範](../AGENTS.md) |
| 打包與發布管線 | [打包與管線](../ci/README.zh-TW.md) |

## 規格與設計

| 文件 | 責任 |
|---|---|
| [產品規格](requirements/spec.md) | 要做到的行為與合成驗收基準 |
| [架構探索規格](requirements/architecture-explorer.md) | 探索頁的情境與驗收案例 |
| [架構](architecture/overview.md) | 元件責任、版本選取、判定與授權規則 |
| [架構探索設計](architecture/architecture-explorer.md) | 呼叫圖契約、走訪與繪圖規則 |
| [介面設計](../DESIGN.md) | 色彩、版面、互動與文案 |
| [詞彙表](../GLOSSARY.md) | 產品用語的定義 |

## 架構決策

| 編號 | 決策 |
|---|---|
| [0001](adr/0001-go-server.md) | 由 Go 接手伺服器 |
| [0002](adr/0002-versioned-service-indexes.md) | 各服務建置索引，跨服務分析 |
| [0003](adr/0003-offline-rfc-contracts.md) | 以版本化契約定位 SAP RFC |
| [0004](adr/0004-evidence-and-ai.md) | 路徑判定與 AI 判讀分列 |
| [0005](adr/0005-ai-integration-boundaries.md) | 服務建置與案件判讀分別管理 AI |
| [0006](adr/0006-deployments-and-index-coverage.md) | 部署時間與索引發布分開記錄 |
| [0007](adr/0007-rudy-for-ai-channels.md) | 以 Rudy 處理判讀管道通訊 |
| [0008](adr/0008-architecture-explorer.md) | 架構探索與影響分析共用資料 |
| [0009](adr/0009-internal-call-visibility.md) | 內部方法只給原始碼讀者 |
| [0010](adr/0010-cache-without-authorization.md) | 只快取不含授權結果的資料 |
| [0011](adr/0011-codes-beside-sentences.md) | 伺服器句子旁附代碼供翻譯 |

## 進度與紀錄

[任務表](tracking/tasks.md)列出狀態、站點導入與放行條件。[驗收紀錄](tracking/devlog/)保存各次的輸入、命令與量測，內容反映當時版本，現行做法以上方文件為準。
