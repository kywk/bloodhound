package site

import (
	"fmt"
	"testing"

	"bloodhound/internal/impact"
)

func BenchmarkPendingReports(b *testing.B) {
	cfg := config{Projects: []Project{{ID: "demo"}}}
	s := &Server{dir: b.TempDir()}
	path := impact.Path{Changes: []int{0}, Status: "affected"}
	for i := range 8 {
		path.Hops = append(path.Hops, impact.Hop{
			Service: fmt.Sprintf("service-%d", i), Version: "v1", Operation: "GET /orders",
			Field: "amount", Use: "僅轉傳",
		})
	}
	var rec record
	for range 1000 {
		rec.Report.Paths = append(rec.Report.Paths, path)
	}
	for i := range 10 {
		rec.Report.ID = fmt.Sprintf("%032x", i)
		rec.Report.AI.Status = "ready"
		if i == 0 {
			rec.Report.AI.Status = "queued"
		}
		if err := persist(s.path("demo", rec.Report.ID), rec); err != nil {
			b.Fatal(err)
		}
	}
	b.ReportAllocs()
	for b.Loop() {
		if pending := s.pending(cfg); len(pending) != 1 {
			b.Fatal(pending)
		}
	}
}
