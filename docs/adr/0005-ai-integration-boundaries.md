# 服務建置與變更案判讀分別管理 AI

前後端的 CI/CD 自行選擇模型、憑證和呼叫管道，可直接使用 LLM Gateway。Bloodhound 只約定如何接收及核對知識，服務建置無須註冊 Bloodhound 的 AI 設定或取得 Corgi 身分。

調查期間，Bloodhound 支援後台設定的 LLM 端點、直接向外部 Agent 發起 A2A 呼叫，以及由 Corgi 路由至已配置的 Agent。MCP 供外部 Agent 按需補查證據。三者共用案件、版本、引用與讀權檢查。失敗時保留原管道，避免將資料送往未選取的目的地。

案件判讀的通訊實作見[改用 Rudy 的決策](0007-rudy-for-ai-channels.md)。操作方式見[服務 CI 的獨立提案作業](../examples/ci/README.zh-TW.md#ai-補充檢索資料)。
