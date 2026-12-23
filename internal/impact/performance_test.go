package impact

import (
	"fmt"
	"testing"
)

func BenchmarkAnalyze(b *testing.B) {
	for _, size := range []int{8, 5000} {
		b.Run(fmt.Sprintf("operations=%d", size), func(b *testing.B) {
			cat := Catalog{Operations: []Operation{operation("catalog")}}
			for i := 1; i < size; i++ {
				id := fmt.Sprintf("consumer-%d", i)
				cat.Operations = append(cat.Operations, operation(id))
				for j := range 10 {
					cat.Edges = append(cat.Edges, edge(id, "catalog", "location", "", "display", j+1))
				}
				if i <= 100 {
					cat.Edges = append(cat.Edges, edge("catalog", id, "location", "location", "forward", 1))
				}
			}
			req := Request{Operation: "catalog", Version: "v1", Changes: []Change{
				{Kind: "remove", Direction: "output", Field: "location"},
			}}
			b.ReportAllocs()
			for b.Loop() {
				r, err := Analyze(cat, req)
				if err != nil || len(r.Paths) != min(1000, 11*(size-1)) {
					b.Fatal(err, len(r.Paths))
				}
			}
		})
	}
}
