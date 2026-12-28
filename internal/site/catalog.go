package site

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"maps"
	"os"
	"os/exec"
	"slices"
	"strings"
	"time"

	"bloodhound/internal/impact"
)

type operationVersion struct{ id, version string }
type serviceVersion struct{ service, version string }

// Selection belongs to a single authorized read. A known but unselected version
// must not turn into a missing-evidence warning for another deployment.
type selection struct {
	catalog   impact.Catalog
	edges     [][]impact.Edge // shared with later reads, so only copied from
	scope     impact.Scope
	at        time.Time
	selected  map[operationVersion]bool // absent = unknown, false = out of scope
	ids       map[string]bool
	requested map[serviceVersion]bool // true once an operation was found
}

func loadCatalog(ctx context.Context, p Project, user string, scope impact.Scope, query string) (impact.Catalog, error) {
	c := selection{
		catalog: impact.Catalog{Operations: []impact.Operation{}, Gaps: []string{}},
		scope:   scope, selected: map[operationVersion]bool{}, ids: map[string]bool{},
		requested: map[serviceVersion]bool{},
	}
	at, err := time.Parse(time.RFC3339, scope.At)
	if err != nil || !slices.Contains(p.Environments, scope.Environment) {
		return c.catalog, errors.New("請選擇有效環境與含時區的查詢時間")
	}
	c.at = at
	for service, vs := range scope.Versions {
		if strings.TrimSpace(service) == "" || len(vs) == 0 || slices.Contains(vs, "") {
			return c.catalog, errors.New("候選版本必須指定服務與至少一個非空白版本")
		}
		for _, v := range vs {
			c.requested[serviceVersion{service, v}] = false
		}
	}
	for _, path := range p.Sources {
		part, err := readSource(path)
		if err != nil {
			return c.catalog, errors.New("無法載入專案契約與對照")
		}
		if err := c.appendPart(part); err != nil {
			return c.catalog, err
		}
	}
	if len(p.Adapter) > 0 {
		part, err := adapterCatalog(ctx, p, user, scope, query, c.catalog.Operations)
		if err != nil {
			return c.catalog, err
		}
		if err := c.appendPart(part); err != nil {
			return c.catalog, err
		}
	}
	c.finish(query)
	return c.catalog, nil
}

func (c *selection) selectVersion(op impact.Operation) bool {
	if op.Environment != "" && op.Environment != c.scope.Environment {
		return false
	}
	if _, pinned := c.scope.Versions[op.Service]; pinned {
		key := serviceVersion{op.Service, op.Version}
		_, wanted := c.requested[key]
		if wanted {
			c.requested[key] = true
		}
		return wanted
	}
	return !op.Candidate && (op.Start == nil || !c.at.Before(*op.Start)) && (op.End == nil || c.at.Before(*op.End))
}

func (c *selection) appendPart(part impact.Catalog) error {
	c.catalog.Operations = slices.Grow(c.catalog.Operations, len(part.Operations))
	for _, op := range part.Operations {
		if op.ID == "" || op.Service == "" || op.Version == "" || op.Name == "" {
			return errors.New("操作缺少識別欄位")
		}
		key := operationVersion{op.ID, op.Version}
		if !c.selectVersion(op) {
			if _, known := c.selected[key]; !known {
				c.selected[key] = false
			}
			continue
		}
		if c.selected[key] {
			return errors.New("操作版本重複，請核對提供端及版本")
		}
		c.selected[key] = true
		c.ids[op.ID] = true
		if op.Fields == nil {
			op.Fields = []impact.Field{}
		}
		c.catalog.Operations = append(c.catalog.Operations, op)
	}
	c.edges = append(c.edges, part.Edges)
	c.catalog.Gaps = append(c.catalog.Gaps, part.Gaps...)
	return nil
}

// Only operator-supplied executables and argument lists are accepted.
func adapterCatalog(ctx context.Context, p Project, user string, scope impact.Scope, query string, local []impact.Operation) (impact.Catalog, error) {
	// SAP systems with imported contracts are not Raggle services.
	pins := maps.Clone(scope.Versions)
	for _, op := range local {
		delete(pins, op.Service)
	}
	scope.Versions = pins
	var part impact.Catalog
	err := runAdapter(ctx, p, struct {
		impact.Scope
		Project string `json:"project"`
		User    string `json:"user"`
		Query   string `json:"query"`
	}{scope, p.ID, user, query}, &part)
	if err != nil {
		return impact.Catalog{}, errors.New("知識庫無法查詢或授權已失效")
	}
	return part, nil
}

func runAdapter(ctx context.Context, p Project, request, out any) error {
	ctx, cancel := context.WithTimeout(ctx, 45*time.Second)
	defer cancel()
	payload, err := json.Marshal(request)
	if err != nil {
		return err
	}
	cmd := exec.CommandContext(ctx, p.Adapter[0], p.Adapter[1:]...)
	cmd.Stdin = bytes.NewReader(payload)
	output, err := cmd.Output()
	if err != nil {
		return err
	}
	return json.Unmarshal(output, out)
}

func (c *selection) finish(query string) {
	cat := &c.catalog
	total := 0
	for _, part := range c.edges {
		total += len(part)
	}
	cat.Edges = make([]impact.Edge, 0, total)
	unpinned, unreadable := false, false
	for _, part := range c.edges {
		for i := range part {
			e := &part[i]
			selected, known := c.selected[operationVersion{e.To, e.Version}]
			if selected {
				cat.Edges = append(cat.Edges, *e)
			}
			unpinned = unpinned || e.Version == ""
			unreadable = unreadable || e.Version != "" && !known && !c.ids[e.To]
		}
	}
	if unpinned {
		cat.Gaps = append(cat.Gaps, "存在未指定消費端版本的對照")
	}
	if unreadable {
		cat.Gaps = append(cat.Gaps, "部分消費端版本沒有可讀的操作，無法展開")
	}
	for key, found := range c.requested {
		if !found {
			cat.Gaps = append(cat.Gaps, fmt.Sprintf("選定版本 %s@%s 缺少可用證據", key.service, key.version))
		}
	}
	slices.Sort(cat.Gaps)
	cat.Gaps = slices.Compact(cat.Gaps)
	if query != "" {
		term := strings.ToLower(query)
		cat.Operations = slices.DeleteFunc(cat.Operations, func(o impact.Operation) bool {
			if o.SearchHit {
				return false
			}
			terms := make([]string, 0, 5+2*len(o.Fields))
			terms = append(terms, o.ID, o.Service, o.Name, o.Module, o.Version)
			for _, f := range o.Fields {
				terms = append(terms, f.Path, f.Type)
			}
			return !strings.Contains(strings.ToLower(strings.Join(terms, " ")), term)
		})
	}
}

func versions(c impact.Catalog) map[string][]string {
	pins := map[string][]string{}
	// Keep common deployments compact without a second map. For a long
	// history, defer deduplication to the sort instead of scanning every pair.
	const scanLimit = 32
	for i := range c.Operations {
		o := &c.Operations[i]
		vv := pins[o.Service]
		if len(vv) >= scanLimit || !slices.Contains(vv, o.Version) {
			pins[o.Service] = append(vv, o.Version)
		}
	}
	for service, vv := range pins {
		slices.Sort(vv)
		if len(vv) > scanLimit {
			pins[service] = slices.Compact(vv)
		}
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
