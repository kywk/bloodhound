package site

import "bloodhound/internal/message"

var (
	// Access. The wording never says which part of a check failed.
	signInRequired    = message.Define("sign_in_required", "請由站點登入並確認專案權限")
	adminRequired     = message.Define("admin_required", "僅專案管理者可設定判讀方式")
	agentKeyRequired  = message.Define("agent_key_required", "需要獨立的 Agent 憑證")
	explorerKeyNeeded = message.Define("explorer_key_required", "需要獨立的 Agent 查詢憑證")
	reportNotFound    = message.Define("report_not_found", "找不到可讀的報告")

	// Scope and catalog.
	versionsInvalid      = message.Define("versions_invalid", "候選版本格式錯誤")
	versionsIncomplete   = message.Define("versions_incomplete", "候選版本必須指定服務與至少一個非空白版本")
	scopeInvalid         = message.Define("scope_invalid", "請選擇有效環境與含時區的查詢時間")
	contractsUnavailable = message.Define("contracts_unavailable", "無法載入專案契約與對照")
	operationIncomplete  = message.Define("operation_incomplete", "操作缺少識別欄位")
	operationDuplicated  = message.Define("operation_duplicated", "操作版本重複，請核對提供端及版本")
	knowledgeUnavailable = message.Define("knowledge_unavailable", "知識庫無法查詢或授權已失效")
	internalsIncomplete  = message.Define("internals_query_incomplete", "請指定服務、操作、版本，以及 http 或 ui 協定")

	// Gaps.
	consumerUnpinned     = message.Define("gap_consumer_version_unset", "存在未指定消費端版本的對照")
	consumerUnreadable   = message.Define("gap_consumer_unreadable", "部分消費端版本沒有可讀的操作，無法展開")
	versionWithoutProof  = message.Define("gap_version_without_evidence", "選定版本 {service}@{version} 缺少可用證據")
	providerOutOfScope   = message.Define("gap_provider_out_of_scope", "部分呼叫的提供端不在目前範圍內")
	aiSettingsUnreadable = message.Define("gap_ai_settings_unavailable", "AI 設定目前無法使用")
	internalsUnavailable = message.Define("internals_unavailable", "無法取得這個版本的內部方法。")

	// Reports.
	caseInvalid       = message.Define("case_invalid", "變更案格式錯誤")
	aiModeUnavailable = message.Define("ai_mode_unavailable", "所選 AI 管道未啟用")
	reportNotSaved    = message.Define("report_not_saved", "報告儲存失敗")
	queueNotUpdated   = message.Define("queue_not_updated", "無法更新排程狀態")
	responseFailed    = message.Define("response_failed", "無法產生回應")
	reportFailed      = message.Define("report_failed", "無法產生報告")

	// AI settings.
	connectionInvalid     = message.Define("connection_invalid", "請核對連線設定")
	connectionFailed      = message.Define("connection_failed", "連線或回應驗證失敗，請核對端點及金鑰設定")
	destinationNotAllowed = message.Define("destination_not_allowed", "端點、模式或金鑰參照不在專案允許清單內")
	providerDuplicated    = message.Define("provider_duplicated", "管道不可重複")
	defaultModeDisabled   = message.Define("default_mode_disabled", "預設管道尚未啟用")
	settingsInvalid       = message.Define("settings_invalid", "設定格式錯誤")
	settingsNotSaved      = message.Define("settings_not_saved", "無法儲存設定")
	settingsUnreadable    = message.Define("settings_unreadable", "設定無法讀取，請核對站點允許清單")
)
