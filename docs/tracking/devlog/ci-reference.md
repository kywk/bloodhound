# 前後端 CI/CD 範例驗收

後續的服務索引與 Bloodhound 發布流程見[完整 CI/CD 驗收](ci-delivery.md)。

2026-12-23 使用 Dogstack 合成服務 `fixtures/nuxt`、`fixtures/spring`。兩者都從同一個 Git 版本 `d993fcd74ec1c999e6bd8c833fbe5564a9d77b72` 匯出。使用 Python 3.12、CodeGraph 1.6.7、Dogstack v3 和 PostgreSQL 16 搭配 pgvector。重播方式見[腳本指南](../../examples/ci/README.zh-TW.md)。

| 項目 | Nuxt | Spring |
|---|---:|---:|
| CodeGraph 檔案 | 15 | 2 |
| 節點／關聯 | 58／79 | 23／26 |
| Dogstack 實體／關聯 | 4／6 | 9／1 |
| Dogstack 覆蓋缺口 | 4 | 3 |

- `python3 -B tests/ci_reference.py -v` 通過，涵蓋兩個服務的索引、合成提案、拒絕 AI 更改受眾及檔案不一致。兩支 shell 入口亦通過 `sh -n`。
- 各自以不同的受限 CI 角色執行 `preview` 與 `release`，重送後仍有 2 份快照、2 筆發布、13 筆實體與 13 筆向量。以前端角色匯入後端快照遭資料庫拒絕。
- 在前端產物中換入後端 CodeGraph 時，發布前的檔案比對失敗。把前端產物交給後端入口亦遭拒絕。
- AI 回覆與向量端點均為本機替身。此次驗收確認資料交接與重送，不評估模型品質。未連線正式站點，未驗證 SAP、前端欄位追蹤或 Go 報告服務。

## 第二輪重播

解析 GitLab YAML 後在本機執行其中的 shell 作業，沒有在正式 GitLab Runner 發布。模擬合併請求、主線發布、部署登記與兩種索引失敗。

- CodeGraph 失敗時缺口可見，仍可匯入同版快照。未配置向量提供者時已發布文字知識並回報向量工作失敗。兩者補建後共 2 份正式快照、13 筆向量。
- 先登記部署再建置知識成功。相同生效事件及下線事件各送兩次，只有一筆 900 秒區間；同一事件改用其他 commit 回報衝突。
- `tests/ci_reference.py` 的兩個框架案例再次通過。正式站點的 CI/CD 自行管理 AI，不需要 Corgi 或 Bloodhound 執行中的服務。
