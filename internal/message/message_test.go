package message

import (
	"encoding/json"
	"errors"
	"fmt"
	"slices"
	"testing"
)

var plain = Define("test_plain", "句子")
var filled = Define("test_filled", "{who} 與 {what}")

func TestMessage(t *testing.T) {
	m := filled.With("who", "{what}", "what", "乙")
	if m.Error() != "{what} 與 乙" || m.Code != "test_filled" || m.Params["who"] != "{what}" || filled.Params != nil {
		t.Fatalf("%+v", m)
	}
	if got := Of(fmt.Errorf("wrapped: %w", m)); got.Error() != m.Error() || got.Code != m.Code {
		t.Fatal(got)
	}
	if got := Of(errors.New("外部")); got.Code != "" || got.Error() != "外部" {
		t.Fatal(got)
	}
	defer func() {
		if recover() == nil {
			t.Fatal("a code was defined twice")
		}
	}()
	Define("test_plain", "另一句")
}

func TestListKeepsCodesInPlace(t *testing.T) {
	l := NewList(plain, filled.With("who", "b", "what", "c"), plain)
	l.Join(List{Gaps: []string{"a"}, GapCodes: []Note{{Code: "from_adapter"}}})
	// Without one code per sentence nothing can be matched safely.
	l.Join(List{Gaps: []string{"x", "y"}, GapCodes: []Note{{Code: "short"}}})
	l = l.Sorted()
	if !slices.Equal(l.Gaps, []string{"a", "b 與 c", "x", "y", "句子"}) {
		t.Fatal(l.Gaps)
	}
	var codes []string
	for _, n := range l.GapCodes {
		codes = append(codes, n.Code)
	}
	if !slices.Equal(codes, []string{"from_adapter", "test_filled", "", "", "test_plain"}) {
		t.Fatal(codes)
	}
	if b, _ := json.Marshal(NewList()); string(b) != `{"gaps":[]}` {
		t.Fatal(string(b))
	}
}
