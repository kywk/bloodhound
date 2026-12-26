package impact

import "slices"

var uses = map[string]string{
	"forward": "僅轉傳", "derive": "衍生計算", "display": "畫面顯示", "branch": "條件判斷",
	"request": "後續送值", "strict": "嚴格解析", "tolerant": "寬鬆解析", "ignore": "未使用",
	"validate": "驗證", "read": "讀取", "unknown": "用途待查",
}

type decision struct{ status, reason, risk string }

// Missing evidence or an uncertain ancestor overrides even an explicit rule.
func (s branch) decide(ch Change, e Edge, evidenceID string) decision {
	if evidenceID == "" || s.uncertain {
		return decision{"unknown", "缺少完整來源或上游映射仍待確認", ""}
	}
	verdict := evaluate(ch, e, s.direction)
	if e.Risk != "" && verdict.status == "affected" && ch.Kind == "semantic_change" {
		verdict.risk = e.Risk
	}
	return verdict
}

func evaluate(c Change, e Edge, direction string) decision {
	pending := decision{"unknown", "缺少足以核對本次變更的解析、使用或傳遞證據", ""}
	if c.Kind == "retire" {
		return decision{"affected", "消費端仍呼叫將下架的操作", "請核對替代操作及錯誤處理"}
	}
	if e.Use == "strict" {
		if c.Kind == "add" && direction == "output" && e.Field == "*" && e.Complete {
			return decision{"affected", "解析器拒絕未知欄位，即使沒有讀取也會拒絕回應", "新增欄位可能導致整份回應解析失敗"}
		}
		if (c.Kind == "add_enum_value" || c.Kind == "type_change") && e.Field != "*" && len(e.Accepts) > 0 {
			if !slices.Contains(e.Accepts, c.After) {
				return decision{"affected", "新值或型別不在解析器接受範圍內", "收到「" + c.After + "」時解析失敗"}
			}
			if e.Complete {
				return decision{"excluded", "解析器接受新值或型別，且已確認沒有其他相依用途", ""}
			}
		}
		return pending
	}
	if e.Use == "ignore" || e.Use == "tolerant" {
		if e.Complete && direction == "output" {
			return decision{"excluded", "已核對解析器相容、沒有讀取且未向下游傳遞", ""}
		}
		return pending
	}
	if c.Kind == "semantic_change" && (c.Before == "" || c.After == "" || c.Before == c.After) {
		return decision{"unknown", "需要可比對的變更前後規則，保留已知路徑", ""}
	}
	if e.Field == "*" && e.Use != "forward" {
		return pending
	}
	if c.Kind == "type_change" && len(e.Accepts) > 0 && !slices.Contains(e.Accepts, c.After) {
		return decision{"affected", "提供端新型別與消費端宣告不相容", "請核對轉型及驗證失敗的處理"}
	}
	switch e.Use {
	case "forward":
		if e.Target == "" && e.Field != "*" {
			return pending
		}
		return decision{"affected", "這一跳會將變更傳給下游，仍須檢查後續用途", ""}
	case "derive":
		return decision{"affected", "此欄位參與計算，輸入改變時衍生結果可能改變", "請依新舊規則重算並核對單位與重複運算"}
	case "display":
		return decision{"affected", "前端直接顯示這個值，須核對顯示內容與格式", ""}
	case "branch", "validate":
		return decision{"affected", "此欄位參與判斷或驗證，可能改變流程分支", "請比較邊界值與未涵蓋的條件"}
	case "request":
		return decision{"affected", "後續請求的參數依賴此欄位", ""}
	}
	return pending
}
