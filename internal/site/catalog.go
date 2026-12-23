package site

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"slices"
	"sort"
	"strings"
	"time"

	"bloodhound/internal/impact"
)

// Only operator-supplied executables and argument lists are accepted.
func loadCatalog(ctx context.Context, p Project, user string, s impact.Scope, query string) (impact.Catalog, error) {
	c := impact.Catalog{Operations: []impact.Operation{}, Gaps: []string{}}
	at, err := time.Parse(time.RFC3339, s.At)
	if err != nil || !slices.Contains(p.Environments, s.Environment) {
		return c, errors.New("請選擇有效環境與含時區的查詢時間")
	}
	for service, vs := range s.Versions {
		if strings.TrimSpace(service) == "" || len(vs) == 0 || slices.Contains(vs, "") {
			return c, errors.New("候選版本必須指定服務與至少一個非空白版本")
		}
	}
	ids := map[[2]string]bool{}
	known := map[[2]string]bool{}
	appendPart := func(part impact.Catalog) error {
		for _, op := range part.Operations {
			if op.ID == "" || op.Service == "" || op.Version == "" || op.Name == "" {
				return errors.New("操作缺少識別欄位")
			}
			known[[2]string{op.ID, op.Version}] = true
			if op.Environment != "" && op.Environment != s.Environment {
				continue
			}
			if vs, ok := s.Versions[op.Service]; ok {
				if !slices.Contains(vs, op.Version) {
					continue
				}
			} else if op.Candidate || op.Start != nil && at.Before(*op.Start) || op.End != nil && !at.Before(*op.End) {
				continue
			}
			k := [2]string{op.ID, op.Version}
			if ids[k] {
				return errors.New("操作版本重複，請核對提供端及版本")
			}
			ids[k] = true
			if op.Fields == nil {
				op.Fields = []impact.Field{}
			}
			c.Operations = append(c.Operations, op)
		}
		c.Edges = append(c.Edges, part.Edges...)
		c.Gaps = append(c.Gaps, part.Gaps...)
		return nil
	}
	for _, path := range p.Sources {
		var part impact.Catalog
		if err := readFile(path, &part); err != nil {
			return c, errors.New("無法載入專案契約與對照")
		}
		if err := appendPart(part); err != nil {
			return c, err
		}
	}
	if len(p.Adapter) > 0 {
		// SAP systems with imported contracts are not Dogstack services.
		pins := map[string][]string{}
		for name, vs := range s.Versions {
			if !slices.ContainsFunc(c.Operations, func(o impact.Operation) bool { return o.Service == name }) {
				pins[name] = vs
			}
		}
		adapterScope := s
		adapterScope.Versions = pins
		ctx, cancel := context.WithTimeout(ctx, 45*time.Second)
		defer cancel()
		payload, _ := json.Marshal(struct {
			impact.Scope
			Project string `json:"project"`
			User    string `json:"user"`
			Query   string `json:"query"`
		}{adapterScope, p.ID, user, query})
		cmd := exec.CommandContext(ctx, p.Adapter[0], p.Adapter[1:]...)
		cmd.Stdin = bytes.NewReader(payload)
		output, err := cmd.Output()
		var part impact.Catalog
		if err != nil || json.Unmarshal(output, &part) != nil {
			return c, errors.New("知識庫無法查詢或授權已失效")
		}
		if err := appendPart(part); err != nil {
			return c, err
		}
	}
	// Ignore maps from an unselected consumer version. Never attach that version's evidence.
	c.Edges = slices.DeleteFunc(c.Edges, func(e impact.Edge) bool {
		if ids[[2]string{e.To, e.Version}] {
			return false
		}
		if e.Version == "" {
			c.Gaps = append(c.Gaps, "存在未指定消費端版本的對照")
		} else if !known[[2]string{e.To, e.Version}] && !slices.ContainsFunc(c.Operations, func(o impact.Operation) bool { return o.ID == e.To }) {
			c.Gaps = append(c.Gaps, "部分消費端版本沒有可讀的操作，無法展開")
		}
		return true
	})
	for service, vs := range s.Versions {
		for _, v := range vs {
			if !slices.ContainsFunc(c.Operations, func(o impact.Operation) bool { return o.Service == service && o.Version == v }) {
				c.Gaps = append(c.Gaps, fmt.Sprintf("選定版本 %s@%s 缺少可用證據", service, v))
			}
		}
	}
	sort.Strings(c.Gaps)
	c.Gaps = slices.Compact(c.Gaps)
	if query != "" {
		c.Operations = slices.DeleteFunc(c.Operations, func(o impact.Operation) bool {
			terms := []string{o.ID, o.Service, o.Name, o.Module, o.Version}
			for _, f := range o.Fields {
				terms = append(terms, f.Path, f.Type)
			}
			return !o.SearchHit && !strings.Contains(strings.ToLower(strings.Join(terms, " ")), strings.ToLower(query))
		})
	}
	return c, nil
}

func versions(c impact.Catalog) map[string][]string {
	pins := map[string][]string{}
	for _, o := range c.Operations {
		if !slices.Contains(pins[o.Service], o.Version) {
			pins[o.Service] = append(pins[o.Service], o.Version)
		}
	}
	for _, vv := range pins {
		sort.Strings(vv)
	}
	return pins
}

func readFile(path string, dst any) error {
	body, err := os.ReadFile(path)
	if err != nil {
		return err
	}
	return json.Unmarshal(body, dst)
}
