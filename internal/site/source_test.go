package site

import (
	"bytes"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"testing"
	"time"

	"bloodhound/internal/impact"
)

// A large offline contract is read again on every report view.
func BenchmarkLargeSource(b *testing.B) {
	var c impact.Catalog
	for i := range 5000 {
		id := fmt.Sprintf("api-%d", i)
		c.Operations = append(c.Operations, impact.Operation{ID: id, Service: fmt.Sprintf("s%d", i%50), Protocol: "http", Name: "GET /" + id, Version: "v1",
			Fields: []impact.Field{{Direction: "output", Path: "amount", Type: "decimal"}}})
		for j := range 10 {
			c.Edges = append(c.Edges, impact.Edge{From: id, To: fmt.Sprintf("api-%d", (i*7+j)%5000), Version: "v1", Direction: "output", Field: "amount", Target: "amount", Use: "forward",
				Source: impact.Source{File: "Demo.java", Line: j + 1, Excerpt: "return order.amount();"}})
		}
	}
	path := filepath.Join(b.TempDir(), "catalog.json")
	body, _ := json.Marshal(c)
	if err := os.WriteFile(path, body, 0600); err != nil {
		b.Fatal(err)
	}
	old := time.Now().Add(-time.Hour)
	if err := os.Chtimes(path, old, old); err != nil {
		b.Fatal(err)
	}
	p := Project{ID: "demo", Environments: []string{"demo"}, Sources: []string{path}}
	scope := impact.Scope{Environment: "demo", At: "2026-12-25T00:00:00Z"}
	b.ReportAllocs()
	for b.Loop() {
		if _, err := loadCatalog(b.Context(), p, "analyst", scope, ""); err != nil {
			b.Fatal(err)
		}
	}
}

func writeSource(t *testing.T, path, name string, age time.Duration) {
	t.Helper()
	body, err := json.Marshal(impact.Catalog{
		Operations: []impact.Operation{{ID: "a", Service: "s", Name: name, Version: "v1"}, {ID: "b", Service: "s", Name: name, Version: "v1"}},
		Edges:      []impact.Edge{{From: "a", To: "gone", Version: "v1"}, {From: "a", To: "b", Version: "v1"}},
	})
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, body, 0600); err != nil {
		t.Fatal(err)
	}
	when := time.Now().Add(-age)
	if err := os.Chtimes(path, when, when); err != nil {
		t.Fatal(err)
	}
}

// Reusing a decoded file must never outlive the file or leak one reader's
// selection into the next read.
func TestSourceReuseFollowsFile(t *testing.T) {
	path := filepath.Join(t.TempDir(), "catalog.json")
	p := Project{ID: "demo", Environments: []string{"demo"}, Sources: []string{path}}
	load := func(versions map[string][]string) (impact.Catalog, error) {
		return loadCatalog(t.Context(), p, "analyst", impact.Scope{Environment: "demo", At: "2026-12-25T00:00:00Z", Versions: versions}, "")
	}
	writeSource(t, path, "one", time.Hour)
	for range 2 {
		c, err := load(nil)
		if err != nil || len(c.Operations) != 2 || len(c.Edges) != 1 || c.Edges[0].To != "b" || len(c.Gaps) != 1 {
			t.Fatal(c, err)
		}
		c.Operations[0].Name, c.Edges[0].To = "changed", "changed"
	}
	if c, err := load(map[string][]string{"s": {"v2"}}); err != nil || len(c.Operations) != 0 || len(c.Edges) != 0 {
		t.Fatal(c, err)
	}
	if c, err := load(nil); err != nil || c.Operations[0].Name != "one" || c.Edges[0].To != "b" {
		t.Fatal(c, err)
	}
	// The same size and a recent timestamp cannot prove the content is unchanged.
	writeSource(t, path, "two", 0)
	if c, err := load(nil); err != nil || c.Operations[0].Name != "two" {
		t.Fatal(c, err)
	}
	info, err := os.Stat(path)
	if err != nil {
		t.Fatal(err)
	}
	body, _ := os.ReadFile(path)
	if err := os.WriteFile(path, bytes.ReplaceAll(body, []byte("two"), []byte("six")), 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.Chtimes(path, info.ModTime(), info.ModTime()); err != nil {
		t.Fatal(err)
	}
	if c, err := load(nil); err != nil || c.Operations[0].Name != "six" {
		t.Fatal(c, err)
	}
	if err := os.Remove(path); err != nil {
		t.Fatal(err)
	}
	if _, err := load(nil); err == nil {
		t.Fatal("a removed source must stop being readable")
	}
}
