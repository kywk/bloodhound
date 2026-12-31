package impact

import (
	"slices"

	"bloodhound/internal/message"
)

type decision struct {
	status       string
	reason, risk message.Message // the risk is empty when there is none
}

var none message.Message

// Missing evidence or an uncertain ancestor overrides even an explicit rule.
func (s branch) decide(ch Change, e Edge, evidenceID string) decision {
	if evidenceID == "" || s.uncertain {
		return decision{"unknown", sourceMissing, none}
	}
	verdict := evaluate(ch, e, s.direction)
	if e.Risk != "" && verdict.status == "affected" && ch.Kind == "semantic_change" {
		verdict.risk = message.Text(e.Risk) // written by whoever reviewed the mapping
	}
	return verdict
}

func evaluate(c Change, e Edge, direction string) decision {
	pending := decision{"unknown", proofMissing, none}
	if c.Kind == "retire" {
		return decision{"affected", retiredStillCalled, riskReplacement}
	}
	if e.Use == "strict" {
		if c.Kind == "add" && direction == "output" && e.Field == "*" && e.Complete {
			return decision{"affected", unknownFieldRejected, riskParseAll}
		}
		if (c.Kind == "add_enum_value" || c.Kind == "type_change") && e.Field != "*" && len(e.Accepts) > 0 {
			if !slices.Contains(e.Accepts, c.After) {
				return decision{"affected", valueNotAccepted, riskParseValue.With("after", c.After)}
			}
			if e.Complete {
				return decision{"excluded", valueAccepted, none}
			}
		}
		return pending
	}
	if e.Use == "ignore" || e.Use == "tolerant" {
		if e.Complete && direction == "output" {
			return decision{"excluded", fieldUnused, none}
		}
		return pending
	}
	if c.Kind == "semantic_change" && (c.Before == "" || c.After == "" || c.Before == c.After) {
		return decision{"unknown", rulesNeeded, none}
	}
	if e.Field == "*" && e.Use != "forward" {
		return pending
	}
	if c.Kind == "type_change" && len(e.Accepts) > 0 && !slices.Contains(e.Accepts, c.After) {
		return decision{"affected", typeIncompatible, riskConversion}
	}
	switch e.Use {
	case "forward":
		if e.Target == "" && e.Field != "*" {
			return pending
		}
		return decision{"affected", changeForwarded, none}
	case "derive":
		return decision{"affected", valueCalculated, riskCalculation}
	case "display":
		return decision{"affected", valueDisplayed, none}
	case "branch", "validate":
		return decision{"affected", valueChecked, riskBoundary}
	case "request":
		return decision{"affected", requestDepends, none}
	}
	return pending
}
