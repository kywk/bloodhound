package site

import (
	"encoding/json"
	"fmt"
	"net/url"
	"path/filepath"
	"slices"
	"testing"

	"bloodhound/internal/ai"
	"bloodhound/internal/impact"
)

func TestCatalogMatchesWithinSelectedVersions(t *testing.T) {
	s, p := fixture(t, ai.Provider{})
	cat := impact.Catalog{
		Operations: []impact.Operation{
			{ID: "invoice", Service: "billing", Name: "GET /invoice", Version: "v1"},
			{ID: "invoice", Service: "billing", Name: "GET /invoice", Version: "v2", Candidate: true, SearchHit: true},
			{ID: "orders", Service: "orders", Name: "GET /orders", Version: "v1", Fields: []impact.Field{{Path: "order.aMount", Type: "decimal"}}},
			{ID: "other", Service: "other", Name: "other", Version: "v1", Environment: "preview", SearchHit: true},
		},
		Edges: []impact.Edge{
			{To: "invoice", Version: "v1"}, {To: "invoice", Version: "v3"},
			{To: "other", Version: "v1"}, {To: "missing", Version: "v1"}, {To: "missing", Version: "v1"},
			{To: "invoice"},
		},
	}
	if err := persist(p.Sources[0], cat); err != nil {
		t.Fatal(err)
	}
	pins := url.QueryEscape(`{"billing":["v2","v3"],"other":["v1"]}`)
	w := call(s, "analyst", "demo", "GET", "/api/catalog?query=AMOUNT&versions="+pins, "")
	var got impact.Catalog
	if w.Code != 200 || json.Unmarshal(w.Body.Bytes(), &got) != nil {
		t.Fatal(w)
	}
	if len(got.Operations) != 2 || got.Operations[0].Version != "v2" || got.Operations[1].ID != "orders" {
		t.Fatal(got.Operations)
	}
	want := []string{"存在未指定消費端版本的對照", "部分消費端版本沒有可讀的操作，無法展開", "選定版本 billing@v3 缺少可用證據", "選定版本 other@v1 缺少可用證據"}
	slices.Sort(want)
	if !slices.Equal(got.Gaps, want) {
		t.Fatal(got.Gaps)
	}
}

// Include JSON decoding and selection, as when reopening a pinned report.
func BenchmarkPinnedCatalog(b *testing.B) {
	p := Project{Environments: []string{"demo"}, Sources: []string{filepath.Join(b.TempDir(), "catalog.json")}}
	scope := impact.Scope{Environment: "demo", At: "2026-01-01T00:00:00Z", Versions: map[string][]string{}}
	var cat impact.Catalog
	for i := range 5000 {
		id := fmt.Sprintf("service-%04d", i)
		scope.Versions[id] = []string{"v1"}
		cat.Operations = append(cat.Operations, impact.Operation{ID: id, Service: id, Name: "GET /orders", Protocol: "http", Version: "v1"})
	}
	if err := persist(p.Sources[0], cat); err != nil {
		b.Fatal(err)
	}
	b.ReportAllocs()
	for b.Loop() {
		c, err := loadCatalog(b.Context(), p, "reader", scope, "")
		if err != nil || len(c.Operations) != 5000 || len(c.Gaps) != 0 {
			b.Fatal(err, len(c.Operations), len(c.Gaps))
		}
	}
}
