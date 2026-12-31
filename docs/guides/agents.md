# 提供 Agent 查詢工具

[English](../en/guides/agents.md) | 繁體中文

[API](api.md) · [判讀管道](providers.md) · [設定參考](configuration.md)

Bloodhound 提供兩個唯讀 MCP 端點，採 Streamable HTTP。用途與憑證各自獨立。

| 端點 | 用途 | 憑證 | 開放時機 |
|---|---|---|---|
| `/mcp/{project}` | 外部 Agent 判讀案件時補查證據 | `mcpKeyEnv` | 只在該案判讀執行中 |
| `/mcp/{project}/explore` | 不建案，直接搜尋操作與呼叫關係 | `explorer.keyEnv` | 設定後隨時可用 |

站點代理單獨轉發 `/mcp/`，保留 Agent 的 `Authorization`，不經使用者登入，也不代填網站代理密鑰。端點只接受迴路位址的 `Host`，代理須改送 `127.0.0.1:8765`，否則回傳 `Forbidden: invalid Host header`。[nginx 範例](../examples/nginx.conf)已包含此設定。

## 外部 Agent 補查證據

Bloodhound 先向外部 Agent 的 A2A 介面送件。若設定 `mcpKeyEnv`，封包另含本案 `mcpGrant`。站點代理須將 `/mcp/{project}` 單獨轉發，保留 Agent 的 Bearer 憑證，禁止代填網站代理密鑰。各專案使用不同的 Agent 密鑰，與 A2A 出站金鑰分開。Agent 由部署端預先取得 MCP 位址與密鑰。

MCP Streamable HTTP 工具 `read_impact_evidence` 接受 `reportId`、`mcpGrant` 和選填的 `evidenceId`。省略證據 ID 時回傳本案的已授權證據。後端只接受執行中的外部 A2A 案件，每次重新核對原使用者及來源。任務完成、失敗或撤權後無法讀取。此服務不接收外部 A2A 派工。

## Agent 查詢呼叫關係

選用功能，讓需求討論用的 Agent 直接搜尋操作並追查呼叫關係，不需先建立變更案。在專案加入 `explorer`，未設定時端點維持關閉。

```json
{"explorer": {"keyEnv": "BH_EXPLORER_TOKEN", "user": "analyst"}}
```

1. 選一位 `readers` 中的使用者。Agent 能看到的操作與該使用者相同，建議使用專供 Agent 的讀者帳號，並在 Raggle 給予最小受眾。持有此金鑰的人都能看到這個範圍。
2. 由服務管理員注入 `keyEnv` 所指的隨機密鑰。它不得與 `proxyKeyEnv`、`mcpKeyEnv`、`destinations` 或其他專案的 `explorer` 共用變數，否則站點設定無效。不同變數也須使用不同的密鑰值。
3. 站點代理單獨轉發 `/mcp/{project}/explore`，保留 Agent 的 Bearer 憑證，禁止代填網站代理密鑰。
4. 在 Agent 的 MCP 設定填入該位址與密鑰，使用 Streamable HTTP。

| 工具 | 用途 |
|---|---|
| `search_operations` | 以 `query` 搜尋操作，最多 50 筆，並回傳總數、採用的 `environment` 與 `at`。 |
| `trace_calls` | 以搜尋結果的 `id` 與 `version` 為 `operation` 與 `version`，查看呼叫端、被呼叫端或兩者。可帶入相同的 `environment` 與 `at`。 |

回應只含操作、呼叫方向、依據、來源位置與缺口，不含內部方法、欄位與節錄。工具為唯讀。每次呼叫都重新讀取目錄，將使用者移出 `readers` 或在 Raggle 撤權後，下一次呼叫即失效。移除 `explorer` 或更換密鑰可單獨停用 Agent。輸入與輸出格式見[設計](../architecture/architecture-explorer.md#agent-查詢第三批選配)。

### 確認可用

在能連到站點的主機執行，將網址與金鑰換成站點的值。回應的 `total` 應大於 0。

```sh
curl --silent --show-error https://bloodhound.example.invalid/mcp/demo/explore \
  --header "Authorization: Bearer $BH_EXPLORER_TOKEN" \
  --header 'Content-Type: application/json' \
  --header 'Accept: application/json, text/event-stream' \
  --data '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search_operations","arguments":{"query":"orders"}}}'
```
