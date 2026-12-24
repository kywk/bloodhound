// Package impact evaluates only the versions and relationships in an authorized catalog.
package impact

import (
	"errors"
	"strings"
	"time"
)

type Field struct {
	Direction string `json:"direction"`
	Path      string `json:"path"`
	Type      string `json:"type"`
}

type Operation struct {
	ID          string     `json:"id"`
	Service     string     `json:"service"`
	Protocol    string     `json:"protocol"`
	Name        string     `json:"name"`
	Module      string     `json:"module,omitempty"`
	Version     string     `json:"version"`
	Fields      []Field    `json:"fields"`
	Environment string     `json:"environment,omitempty"`
	Start       *time.Time `json:"start,omitempty"`
	End         *time.Time `json:"end,omitempty"`
	Candidate   bool       `json:"candidate,omitempty"`
	SearchHit   bool       `json:"searchHit,omitempty"`
}

type Source struct {
	File    string `json:"file"`
	Line    int    `json:"line,omitempty"`
	Symbol  string `json:"symbol,omitempty"`
	Excerpt string `json:"excerpt,omitempty"`
}

type Edge struct {
	From      string   `json:"from"`
	To        string   `json:"to"`
	Version   string   `json:"version"` // consumer version
	Upstream  string   `json:"upstream,omitempty"`
	Direction string   `json:"direction"`
	Field     string   `json:"field"`
	Target    string   `json:"target,omitempty"`
	Use       string   `json:"use"`
	Group     string   `json:"group,omitempty"`
	Risk      string   `json:"risk,omitempty"`
	Accepts   []string `json:"accepts,omitempty"`
	Complete  bool     `json:"complete,omitempty"`
	// Relation tells the call graph whether an edge is a call, a field flow or
	// a supplied parameter. Analysis ignores it and reports never contain it.
	Relation string `json:"relation,omitempty"`
	Source
}

type Catalog struct {
	Operations []Operation `json:"operations"`
	Edges      []Edge      `json:"edges"`
	Gaps       []string    `json:"gaps"`
}

type Scope struct {
	Environment string              `json:"environment"`
	At          string              `json:"at"`
	Versions    map[string][]string `json:"versions"`
}
type Change struct {
	Kind      string `json:"kind"`
	Direction string `json:"direction"`
	Field     string `json:"field"`
	Before    string `json:"before"`
	After     string `json:"after"`
	Example   string `json:"example"`
}
type Request struct {
	Scope
	Operation string   `json:"operation"`
	Version   string   `json:"version"`
	Changes   []Change `json:"changes"`
	Mode      string   `json:"mode"`
}
type Evidence struct {
	ID      string `json:"id"`
	Service string `json:"service"`
	Version string `json:"version"`
	Source
}
type Hop struct {
	Service    string `json:"service"`
	Operation  string `json:"operation"`
	Version    string `json:"version"`
	Field      string `json:"field"`
	Use        string `json:"use"`
	EvidenceID string `json:"evidenceId,omitempty"`
	id         string
	protocol   string
}
type Path struct {
	Status  string `json:"status"`
	Reason  string `json:"reason"`
	Risk    string `json:"risk,omitempty"`
	Changes []int  `json:"changes"`
	Hops    []Hop  `json:"hops"`
}
type Stats struct {
	Services int `json:"services"`
	APIs     int `json:"apis"`
	Features int `json:"features"`
	Unknown  int `json:"unknown"`
	Affected int `json:"affected"`
	Excluded int `json:"excluded"`
}
type Result struct {
	Paths    []Path     `json:"paths"`
	Evidence []Evidence `json:"evidence"`
	Gaps     []string   `json:"gaps"`
	Stats    Stats      `json:"stats"`
}

func (r Request) validate() error {
	if r.Operation == "" || r.Version == "" || len(r.Changes) == 0 || len(r.Changes) > 64 {
		return errors.New("請選擇一個有版本的操作並提供 1 至 64 項異動")
	}
	for _, c := range r.Changes {
		if len(c.Field) > 1024 || len(c.Before) > 8192 || len(c.After) > 8192 || len(c.Example) > 8192 {
			return errors.New("欄位路徑上限為 1024 位元組，新舊規則與範例各為 8192 位元組")
		}
		if c.Kind == "retire" && len(r.Changes) == 1 {
			continue
		}
		switch c.Direction {
		case "input", "output", "changing", "tables":
		default:
			return errors.New("請選擇欄位方向")
		}
		if strings.TrimSpace(c.Field) == "" || c.Field == "*" {
			return errors.New("請指定欄位路徑")
		}
		switch c.Kind {
		case "add", "remove", "semantic_change":
		case "type_change", "add_enum_value":
			if strings.TrimSpace(c.After) == "" {
				return errors.New("請填寫變更後的型別或新增列舉值")
			}
		default:
			return errors.New("不支援的變更種類，整支操作下架應單獨送出")
		}
	}
	return nil
}
