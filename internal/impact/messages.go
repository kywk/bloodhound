package impact

import "bloodhound/internal/message"

// How a consumer uses a field. The keys are the values of Edge.Use.
var uses = map[string]message.Message{
	"forward":  message.Define("use_forward", "僅轉傳"),
	"derive":   message.Define("use_derive", "衍生計算"),
	"display":  message.Define("use_display", "畫面顯示"),
	"branch":   message.Define("use_branch", "條件判斷"),
	"request":  message.Define("use_request", "後續送值"),
	"strict":   message.Define("use_strict", "嚴格解析"),
	"tolerant": message.Define("use_tolerant", "寬鬆解析"),
	"ignore":   message.Define("use_ignore", "未使用"),
	"validate": message.Define("use_validate", "驗證"),
	"read":     message.Define("use_read", "讀取"),
	"unknown":  message.Define("use_unknown", "用途待查"),
}

var (
	useOrigin  = message.Define("use_origin", "上游變更")
	useRetired = message.Define("use_retired", "呼叫已下架操作")

	// Verdict reasons.
	sourceMissing        = message.Define("source_missing", "缺少完整來源或上游映射仍待確認")
	proofMissing         = message.Define("proof_missing", "缺少足以核對本次變更的解析、使用或傳遞證據")
	retiredStillCalled   = message.Define("retired_still_called", "消費端仍呼叫將下架的操作")
	unknownFieldRejected = message.Define("unknown_field_rejected", "解析器拒絕未知欄位，即使沒有讀取也會拒絕回應")
	valueNotAccepted     = message.Define("value_not_accepted", "新值或型別不在解析器接受範圍內")
	valueAccepted        = message.Define("value_accepted", "解析器接受新值或型別，且已確認沒有其他相依用途")
	fieldUnused          = message.Define("field_unused", "已核對解析器相容、沒有讀取且未向下游傳遞")
	rulesNeeded          = message.Define("rules_needed", "需要可比對的變更前後規則，保留已知路徑")
	typeIncompatible     = message.Define("type_incompatible", "提供端新型別與消費端宣告不相容")
	changeForwarded      = message.Define("change_forwarded", "這一跳會將變更傳給下游，仍須檢查後續用途")
	valueCalculated      = message.Define("value_calculated", "此欄位參與計算，輸入改變時衍生結果可能改變")
	valueDisplayed       = message.Define("value_displayed", "前端直接顯示這個值，須核對顯示內容與格式")
	valueChecked         = message.Define("value_checked", "此欄位參與判斷或驗證，可能改變流程分支")
	requestDepends       = message.Define("request_depends", "後續請求的參數依賴此欄位")

	// Reasons for stopping, and findings about the search itself.
	fieldNotInContract     = message.Define("field_not_in_contract", "此版本契約未收錄指定方向與欄位，仍列出可追查的候選")
	callCycle              = message.Define("call_cycle", "遇到回呼迴圈，停止重複展開")
	hopLimit               = message.Define("hop_limit", "達到 16 跳上限")
	noConsumer             = message.Define("no_consumer", "沒有可查證的消費端，請核對索引涵蓋範圍")
	consumerVersionMissing = message.Define("consumer_version_missing", "缺少對應的消費端版本")
	sharedUse              = message.Define("shared_use", "多欄位共同用於「{group}」，請比對新舊規則的組合效果")
	queryLimit             = message.Define("query_limit", "到達查詢上限，其餘路徑待確認")

	// Risks.
	riskReplacement = message.Define("risk_replacement", "請核對替代操作及錯誤處理")
	riskParseAll    = message.Define("risk_parse_all", "新增欄位可能導致整份回應解析失敗")
	riskParseValue  = message.Define("risk_parse_value", "收到「{after}」時解析失敗")
	riskConversion  = message.Define("risk_conversion", "請核對轉型及驗證失敗的處理")
	riskCalculation = message.Define("risk_calculation", "請依新舊規則重算並核對單位與重複運算")
	riskBoundary    = message.Define("risk_boundary", "請比較邊界值與未涵蓋的條件")

	// Invalid requests.
	caseIncomplete       = message.Define("case_incomplete", "請選擇一個有版本的操作並提供 1 至 64 項異動")
	changeTooLong        = message.Define("change_too_long", "欄位路徑上限為 1024 位元組，新舊規則與範例各為 8192 位元組")
	directionRequired    = message.Define("direction_required", "請選擇欄位方向")
	fieldRequired        = message.Define("field_required", "請指定欄位路徑")
	newValueRequired     = message.Define("new_value_required", "請填寫變更後的型別或新增列舉值")
	changeKindInvalid    = message.Define("change_kind_invalid", "不支援的變更種類，整支操作下架應單獨送出")
	operationUnavailable = message.Define("operation_unavailable", "所選版本中沒有可用的上游操作")
)
