// Package message pairs every sentence the pages may show with a stable code.
// The server writes Chinese. Pages in other languages look the code up.
package message

import (
	"cmp"
	"errors"
	"maps"
	"slices"
	"strings"
)

// Note names a sentence. It is empty for text that another system wrote.
type Note struct {
	Code   string            `json:"code,omitempty"`
	Params map[string]string `json:"params,omitempty"`
}

// Message is a defined sentence. It can be returned as an error.
type Message struct {
	Note
	text string
}

var defined = map[string]string{}

// Define registers a sentence during package setup. Parameters appear as {name}
// and may hold only what the sentence itself reveals.
func Define(code, text string) Message {
	if _, taken := defined[code]; taken {
		panic("message code defined twice: " + code)
	}
	defined[code] = text
	return Message{Note{Code: code}, text}
}

// Text wraps a sentence from another source. It has no code.
func Text(text string) Message { return Message{text: text} }

// With fills in parameters, given as pairs of name and value.
func (m Message) With(pairs ...string) Message {
	params := make(map[string]string, len(pairs)/2)
	names := make([]string, len(pairs))
	for i := 0; i < len(pairs); i += 2 {
		params[pairs[i]] = pairs[i+1]
		names[i], names[i+1] = "{"+pairs[i]+"}", pairs[i+1]
	}
	return Message{Note{m.Code, params}, strings.NewReplacer(names...).Replace(m.text)}
}

func (m Message) Error() string  { return m.text }
func (m Message) String() string { return m.text }

// Of returns the message inside an error, or its plain text.
func Of(err error) Message {
	var m Message
	if errors.As(err, &m) {
		return m
	}
	return Text(err.Error())
}

// All returns every defined code with its sentence.
func All() map[string]string { return maps.Clone(defined) }

// List holds sentences and, at the same positions, their codes.
type List struct {
	Gaps     []string `json:"gaps"`
	GapCodes []Note   `json:"gapCodes,omitempty"`
}

func NewList(messages ...Message) List {
	l := List{Gaps: []string{}, GapCodes: []Note{}}
	for _, m := range messages {
		l.Add(m)
	}
	return l
}

func (l *List) Add(m Message) {
	l.Gaps = append(l.Gaps, m.text)
	l.GapCodes = append(l.GapCodes, m.Note)
}

// Join copies other. Text without a matching code list keeps its own words.
func (l *List) Join(other List) {
	paired := len(other.Gaps) == len(other.GapCodes)
	for i, text := range other.Gaps {
		m := Text(text)
		if paired {
			m.Note = other.GapCodes[i]
		}
		l.Add(m)
	}
}

// Sorted orders the sentences and drops repeats.
func (l List) Sorted() List {
	order := make([]int, len(l.Gaps))
	for i := range order {
		order[i] = i
	}
	slices.SortStableFunc(order, func(a, b int) int { return cmp.Compare(l.Gaps[a], l.Gaps[b]) })
	sorted := NewList()
	for _, i := range order {
		if n := len(sorted.Gaps); n > 0 && sorted.Gaps[n-1] == l.Gaps[i] {
			continue
		}
		sorted.Add(Message{l.GapCodes[i], l.Gaps[i]})
	}
	return sorted
}
