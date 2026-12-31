package impact

import (
	"fmt"
	"strings"
	"testing"
)

// Pin the documented verdict order, one row per rule.
func TestVerdicts(t *testing.T) {
	change := func(kind string) Change { return Change{Kind: kind, Before: "a", After: "b"} }
	same := Change{Kind: "semantic_change", Before: "a", After: "a"}
	for name, tc := range map[string]struct {
		change    Change
		edge      Edge
		direction string
		status    string
		risk      bool
	}{
		"retired operation":        {change("retire"), Edge{Use: "unknown"}, "", "affected", true},
		"strict new field":         {change("add"), Edge{Use: "strict", Field: "*", Complete: true}, "output", "affected", true},
		"strict new input":         {change("add"), Edge{Use: "strict", Field: "*", Complete: true}, "input", "unknown", false},
		"strict incomplete":        {change("add"), Edge{Use: "strict", Field: "*"}, "output", "unknown", false},
		"strict rejects value":     {change("add_enum_value"), Edge{Use: "strict", Field: "x", Accepts: []string{"a"}}, "output", "affected", true},
		"strict accepts value":     {change("add_enum_value"), Edge{Use: "strict", Field: "x", Accepts: []string{"b"}, Complete: true}, "output", "excluded", false},
		"strict accepts, open":     {change("add_enum_value"), Edge{Use: "strict", Field: "x", Accepts: []string{"b"}}, "output", "unknown", false},
		"ignored output":           {change("remove"), Edge{Use: "ignore", Field: "x", Complete: true}, "output", "excluded", false},
		"ignored input":            {change("remove"), Edge{Use: "ignore", Field: "x", Complete: true}, "input", "unknown", false},
		"tolerant, incomplete":     {change("remove"), Edge{Use: "tolerant", Field: "*"}, "output", "unknown", false},
		"same rule":                {same, Edge{Use: "display", Field: "x"}, "output", "unknown", false},
		"generic use":              {change("remove"), Edge{Use: "display", Field: "*"}, "output", "unknown", false},
		"incompatible type":        {change("type_change"), Edge{Use: "display", Field: "x", Accepts: []string{"a"}}, "output", "affected", true},
		"whole payload":            {change("remove"), Edge{Use: "forward", Field: "*"}, "output", "affected", false},
		"forward without a target": {change("remove"), Edge{Use: "forward", Field: "x"}, "output", "unknown", false},
		"derived value":            {change("remove"), Edge{Use: "derive", Field: "x"}, "output", "affected", true},
		"shown value":              {change("remove"), Edge{Use: "display", Field: "x"}, "output", "affected", false},
		"branch":                   {change("remove"), Edge{Use: "branch", Field: "x"}, "output", "affected", true},
		"later request":            {change("remove"), Edge{Use: "request", Field: "x"}, "output", "affected", false},
		"read only":                {change("remove"), Edge{Use: "read", Field: "x"}, "output", "unknown", false},
	} {
		got := evaluate(tc.change, tc.edge, tc.direction)
		if got.status != tc.status || (got.risk.Code != "") != tc.risk || got.reason.Code == "" {
			t.Errorf("%s: %+v", name, got)
		}
	}
}

func TestRequestValidation(t *testing.T) {
	good := Change{Kind: "remove", Direction: "output", Field: "x"}
	with := func(edit func(*Change)) []Change {
		c := good
		edit(&c)
		return []Change{c}
	}
	for name, tc := range map[string]struct {
		changes []Change
		ok      bool
	}{
		"one":           {[]Change{good}, true},
		"64":            {make64(good, 64), true},
		"65":            {make64(good, 65), false},
		"none":          {nil, false},
		"retire alone":  {[]Change{{Kind: "retire"}}, true},
		"retire plus":   {[]Change{{Kind: "retire"}, good}, false},
		"direction":     {with(func(c *Change) { c.Direction = "sideways" }), false},
		"blank field":   {with(func(c *Change) { c.Field = " " }), false},
		"wildcard":      {with(func(c *Change) { c.Field = "*" }), false},
		"kind":          {with(func(c *Change) { c.Kind = "rename" }), false},
		"type required": {with(func(c *Change) { c.Kind = "type_change" }), false},
		"enum given":    {with(func(c *Change) { c.Kind, c.After = "add_enum_value", "NEW" }), true},
		"field limit":   {with(func(c *Change) { c.Field = strings.Repeat("x", 1025) }), false},
		"example limit": {with(func(c *Change) { c.Example = strings.Repeat("x", 8193) }), false},
	} {
		if err := (Request{Operation: "a", Version: "1", Changes: tc.changes}).validate(); (err == nil) != tc.ok {
			t.Errorf("%s: %v", name, err)
		}
	}
	if _, err := Analyze(Catalog{}, Request{Operation: "a", Version: "1", Changes: []Change{good}}); err == nil {
		t.Error("an operation outside the catalog cannot be analyzed")
	}
}

func make64(c Change, n int) []Change {
	all := make([]Change, n)
	for i := range all {
		all[i] = c
	}
	return all
}

func TestHopAndPathLimits(t *testing.T) {
	remove := Change{Kind: "remove", Direction: "output", Field: "location"}
	chain := Catalog{Operations: []Operation{operation("catalog")}}
	from := "catalog"
	for i := range 20 {
		to := fmt.Sprintf("step%02d", i)
		chain.Operations = append(chain.Operations, operation(to))
		chain.Edges = append(chain.Edges, edge(from, to, "location", "location", "forward", i+1))
		from = to
	}
	r := analyze(t, chain, remove)
	last := r.Paths[len(r.Paths)-1]
	if len(r.Paths) != 17 || last.Status != "unknown" || !strings.Contains(last.Reason, "16 跳") || len(last.Hops) != 17 {
		t.Fatal(len(r.Paths), last)
	}
	for extra, stopped := range map[int]bool{0: false, 1: true} {
		wide := Catalog{Operations: []Operation{operation("catalog"), operation("ui")}}
		for i := range 1000 + extra {
			wide.Edges = append(wide.Edges, edge("catalog", "ui", "location", "", "display", i+1))
		}
		if r := analyze(t, wide, remove); len(r.Paths) != 1000 || (len(r.Gaps) == 1) != stopped {
			t.Fatal(extra, len(r.Paths), r.Gaps)
		}
	}
}

func TestRetireCountsCallSites(t *testing.T) {
	cat := Catalog{Operations: []Operation{operation("catalog"), operation("orders")}}
	for _, field := range []string{"a", "b"} { // two fields at one call site
		cat.Edges = append(cat.Edges, edge("catalog", "orders", field, field, "forward", 1))
	}
	cat.Edges = append(cat.Edges, edge("catalog", "orders", "a", "", "display", 2))
	r := analyze(t, cat, Change{Kind: "retire"})
	if len(r.Paths) != 2 || r.Stats.Affected != 2 || r.Stats.Services != 1 || r.Paths[0].Hops[1].Field != "" {
		t.Fatal(r)
	}
}

func TestUnlistedFieldAndMissingConsumer(t *testing.T) {
	cat := Catalog{Operations: []Operation{operation("catalog")}}
	c := Change{Kind: "remove", Direction: "output", Field: "ghost"}
	if r := analyze(t, cat, c); r.Stats.Unknown != 2 || !strings.Contains(r.Paths[1].Reason, "沒有可查證的消費端") {
		t.Fatal(r)
	}
	cat.Edges = []Edge{edge("catalog", "gone", "ghost", "", "display", 1)}
	if r := analyze(t, cat, c); r.Stats.Unknown != 2 || !strings.Contains(r.Paths[1].Reason, "缺少對應的消費端版本") {
		t.Fatal(r)
	}
}
