package ai

import "bloodhound/internal/message"

var (
	// Invalid settings.
	urlInvalid      = message.Define("url_invalid", "無效的服務基底網址")
	timeoutInvalid  = message.Define("timeout_invalid", "逾時須為 0 至 3600 秒")
	keyNameInvalid  = message.Define("key_name_invalid", "金鑰環境變數名稱無效")
	modelInvalid    = message.Define("model_invalid", "模型名稱無效")
	corgiIncomplete = message.Define("corgi_incomplete", "Corgi 需要有效的 Project、發布別名與金鑰環境變數")
	modeUnknown     = message.Define("mode_unknown", "未知的判讀管道")

	// Connection tests.
	modelListMissing  = message.Define("model_list_missing", "端點未提供模型清單，無法在不推論的情況下確認連線")
	agentCardMissing  = message.Define("agent_card_missing", "找不到與設定網址相符的 A2A 1.0 HTTP+JSON Agent 名片，無法在不派工的情況下確認連線")
	targetUnsupported = message.Define("target_unsupported", "發布目標不支援 A2A 1.0 或執行回條")
	targetUnresolved  = message.Define("target_unresolved", "無法確認發布目標，請核對 Project 是否為正式 ID（不可用 slug）、發布別名與狀態、端點及金鑰設定")
	contractMissing   = message.Define("contract_missing", "發布目標沒有輸入契約，請先在 Corgi 設定")
)
