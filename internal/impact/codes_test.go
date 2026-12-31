package impact

import (
	"encoding/json"
	"strings"
	"testing"

	"bloodhound/internal/message"
)

// sentence rebuilds a text from its code, so code and text cannot drift apart.
func sentence(code string, params map[string]string) string {
	text := message.All()[code]
	for name, value := range params {
		text = strings.ReplaceAll(text, "{"+name+"}", value)
	}
	return text
}

func checkCodes(t *testing.T, r Result, seen map[string]bool) {
	t.Helper()
	for _, p := range r.Paths {
		if p.ReasonCode == "" || sentence(p.ReasonCode, p.ReasonParams) != p.Reason {
			t.Fatalf("reason: %+v", p)
		}
		if p.RiskCode == "" && p.RiskParams != nil || p.RiskCode != "" && sentence(p.RiskCode, p.RiskParams) != p.Risk {
			t.Fatalf("risk: %+v", p)
		}
		seen[p.ReasonCode], seen[p.RiskCode] = true, true
		for _, h := range p.Hops {
			if h.UseCode == "" || sentence(h.UseCode, nil) != h.Use {
				t.Fatalf("use: %+v", h)
			}
			seen[h.UseCode] = true
		}
	}
	if len(r.GapCodes) != len(r.Gaps) {
		t.Fatal(r.List)
	}
	for i, n := range r.GapCodes {
		if n.Code != "" && sentence(n.Code, n.Params) != r.Gaps[i] {
			t.Fatal(r.List)
		}
		seen[n.Code] = true
	}
}

func TestResultCarriesCodes(t *testing.T) {
	op := func(id string) Operation {
		return Operation{ID: id, Service: id, Name: id, Protocol: "http", Version: "v1", Fields: []Field{{"output", "a", "x"}, {"output", "b", "x"}}}
	}
	use := func(to, field, use string) Edge {
		return Edge{From: "root", To: to, Version: "v1", Direction: "output", Field: field, Use: use, Source: Source{File: "f", Line: 1}}
	}
	reviewed := use("reviewed", "a", "derive")
	reviewed.Risk = "審核者寫的風險"
	grouped := []Edge{use("sum", "a", "derive"), use("sum", "b", "derive")}
	for i := range grouped {
		grouped[i].Group = "合計"
	}
	strict := use("strict", "a", "strict")
	strict.Accepts = []string{"old"}
	cat := Catalog{Operations: []Operation{op("root"), op("reviewed"), op("sum"), op("strict"), op("open")},
		Edges: append(grouped, reviewed, strict, use("open", "a", "made-up"), use("gone", "a", "display"))}
	cat.Add(message.Text("外部缺口"))
	seen := map[string]bool{}
	change := func(kind, field string) Change {
		return Change{Kind: kind, Direction: "output", Field: field, Before: "old", After: "新值"}
	}
	r, err := Analyze(cat, Request{Operation: "root", Version: "v1", Changes: []Change{change("semantic_change", "a"), change("semantic_change", "b")}})
	if err != nil {
		t.Fatal(err)
	}
	checkCodes(t, r, seen)
	if r.GapCodes[0].Code != "" || r.Gaps[0] != "外部缺口" {
		t.Fatal(r.List)
	}
	for _, p := range r.Paths {
		if p.Risk == reviewed.Risk && p.RiskCode != "" {
			t.Fatal("a reviewed risk is not ours to translate", p)
		}
	}
	for _, kind := range []string{"add_enum_value", "remove", "retire"} {
		r, err := Analyze(cat, Request{Operation: "root", Version: "v1", Changes: []Change{change(kind, "missing")}})
		if kind == "add_enum_value" {
			r, err = Analyze(cat, Request{Operation: "root", Version: "v1", Changes: []Change{change(kind, "a")}})
		}
		if err != nil {
			t.Fatal(err)
		}
		checkCodes(t, r, seen)
	}
	for _, code := range []string{"use_origin", "use_retired", "use_derive", "use_unknown", "value_calculated", "risk_calculation",
		"risk_parse_value", "value_not_accepted", "shared_use", "field_not_in_contract", "consumer_version_missing", "proof_missing", "retired_still_called"} {
		if !seen[code] {
			t.Error("never produced:", code)
		}
	}

	// The plain copy is byte for byte what earlier versions stored.
	before, _ := json.Marshal(r)
	b, _ := json.Marshal(r.WithoutCodes())
	if strings.Contains(string(b), "Code") || strings.Contains(string(b), "Params") || !strings.Contains(string(b), "多欄位共同用於「合計」") {
		t.Fatal(string(b))
	}
	if after, _ := json.Marshal(r); string(after) != string(before) {
		t.Fatal("the original result changed")
	}
}

func TestStopReasonsAndErrorsCarryCodes(t *testing.T) {
	seen := map[string]bool{}
	loop := Catalog{Operations: []Operation{{ID: "a", Service: "a", Name: "a", Version: "v1", Fields: []Field{{"output", "x", ""}}}}}
	req := Request{Operation: "a", Version: "v1", Changes: []Change{{Kind: "remove", Direction: "output", Field: "x"}}}
	r, _ := Analyze(loop, req)
	checkCodes(t, r, seen)
	loop.Edges = []Edge{{From: "a", To: "a", Version: "v1", Direction: "output", Field: "x", Target: "x", Use: "forward", Source: Source{File: "f", Line: 1}}}
	r, _ = Analyze(loop, req)
	checkCodes(t, r, seen)
	for i := range 1100 {
		e := loop.Edges[0]
		e.Use, e.Line = "display", i+2
		loop.Edges = append(loop.Edges, e)
	}
	r, _ = Analyze(loop, req)
	checkCodes(t, r, seen)
	for _, code := range []string{"no_consumer", "call_cycle", "query_limit"} {
		if !seen[code] {
			t.Error("never produced:", code)
		}
	}

	good := req.Changes[0]
	for code, edit := range map[string]func(*Request, *Change){
		"case_incomplete":       func(r *Request, _ *Change) { r.Version = "" },
		"change_too_long":       func(_ *Request, c *Change) { c.After = strings.Repeat("x", 8193) },
		"direction_required":    func(_ *Request, c *Change) { c.Direction = "" },
		"field_required":        func(_ *Request, c *Change) { c.Field = "*" },
		"new_value_required":    func(_ *Request, c *Change) { c.Kind = "type_change" },
		"change_kind_invalid":   func(_ *Request, c *Change) { c.Kind = "other" },
		"operation_unavailable": func(r *Request, _ *Change) { r.Operation = "gone" },
	} {
		bad, c := req, good
		edit(&bad, &c)
		bad.Changes = []Change{c}
		_, err := Analyze(loop, bad)
		if err == nil || message.Of(err).Code != code || err.Error() != message.All()[code] {
			t.Error(code, err)
		}
	}
}
