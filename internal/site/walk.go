package site

import (
	"iter"
	"slices"
	"strings"
)

// The limits, order and stopping rules here repeat walk in web/graph-model.js.
// TestTraceMatchesPage compares the two, so change them together.
const walkNodes, walkLinks, walkDepth, walkDefault = 300, 1000, 8, 3

type callModel struct {
	nodes   []graphNode
	links   []graphLink
	out, in [][]int // link indexes by caller and by callee
}

type tracedNode struct {
	graphNode
	Level int `json:"level"` // negative = caller side, positive = callee side
}

type trace struct {
	Nodes        []tracedNode `json:"nodes"`
	Links        []graphLink  `json:"links"`
	DepthLimited bool         `json:"depthLimited"`
	SizeLimited  bool         `json:"sizeLimited"`
}

func newCallModel(nodes []graphNode, links []graphLink) callModel {
	m := callModel{nodes, links, make([][]int, len(nodes)), make([][]int, len(nodes))}
	for i, l := range links {
		m.out[l.Caller] = append(m.out[l.Caller], i)
		m.in[l.Callee] = append(m.in[l.Callee], i)
	}
	return m
}

// peers counts distinct operations on one side. Links are unique per pair.
func (m callModel) peers(links []int) int {
	n := 0
	for _, i := range links {
		if m.links[i].Caller != m.links[i].Callee {
			n++
		}
	}
	return n
}

func (m callModel) search(query string) []int {
	terms := strings.Fields(strings.ToLower(query))
	found := []int{}
	for i, n := range m.nodes {
		text := strings.ToLower(strings.Join([]string{n.ID, n.Name, n.Service, n.Module, n.Version}, " "))
		if !slices.ContainsFunc(terms, func(term string) bool { return !strings.Contains(text, term) }) {
			found = append(found, i)
		}
	}
	return found
}

type walkSide struct {
	sign int
	seen map[int]bool
	edge []int
}

func (m callModel) next(node, sign int) iter.Seq[int] {
	return func(yield func(int) bool) {
		links := m.out[node]
		if sign < 0 {
			links = m.in[node]
		}
		for _, i := range links {
			peer := m.links[i].Callee
			if sign < 0 {
				peer = m.links[i].Caller
			}
			if !yield(peer) {
				return
			}
		}
	}
}

func (m callModel) hasUnseen(sides []*walkSide, levels map[int]int) bool {
	for _, side := range sides {
		for _, node := range side.edge {
			for peer := range m.next(node, side.sign) {
				if _, shown := levels[peer]; !shown {
					return true
				}
			}
		}
	}
	return false
}

// Callers and callees are separate walks. Turning around on the way would pull
// in every unrelated operation that shares a provider.
func (m callModel) walk(start int, direction string, depth int) trace {
	levels, order := map[int]int{start: 0}, []int{start}
	var sides []*walkSide
	if direction != "callers" {
		sides = append(sides, &walkSide{1, map[int]bool{start: true}, []int{start}})
	}
	if direction != "callees" {
		sides = append(sides, &walkSide{-1, map[int]bool{start: true}, []int{start}})
	}
	full := false
discover:
	for step := 1; step <= depth && len(order) < len(m.nodes); step++ {
		for _, side := range sides {
			var reached []int
			for _, node := range side.edge {
				for peer := range m.next(node, side.sign) {
					if side.seen[peer] {
						continue
					}
					if _, shown := levels[peer]; !shown {
						if len(levels) >= walkNodes {
							full = true
							break discover
						}
						levels[peer] = side.sign * step
						order = append(order, peer)
					}
					side.seen[peer] = true
					reached = append(reached, peer)
				}
			}
			side.edge = reached
		}
	}
	more := !full && len(order) < len(m.nodes) && m.hasUnseen(sides, levels)
	t := trace{Nodes: make([]tracedNode, len(order)), DepthLimited: more, SizeLimited: full}
	place := make(map[int]int, len(order))
	candidates := 0
	for i, node := range order {
		candidates += len(m.out[node])
		place[node] = i
		t.Nodes[i] = tracedNode{m.nodes[node], levels[node]}
	}
	t.Links = make([]graphLink, 0, min(candidates, walkLinks))
	// With every node visible the total is exact, even before collecting links.
	if len(order) == len(m.nodes) && candidates > walkLinks {
		t.SizeLimited = true
		m.nearestLinks(&t, order, place, depth)
		return t
	}
	for caller, node := range order {
		for _, i := range m.out[node] {
			l := m.links[i]
			callee, shown := place[l.Callee]
			if !shown {
				continue
			}
			if len(t.Links) == walkLinks {
				t.SizeLimited = true
				m.nearestLinks(&t, order, place, depth)
				return t
			}
			l.Caller, l.Callee = caller, callee
			t.Links = append(t.Links, l)
		}
	}
	return t
}

// Only overflowing walks change order. BFS visits callers by distance,
// so replaying each band preserves ties without sorting every link.
func (m callModel) nearestLinks(t *trace, order []int, place map[int]int, depth int) {
	t.Links = t.Links[:0]
	distance := func(i int) int {
		level := t.Nodes[i].Level
		return max(level, -level)
	}
	for band := 0; band <= depth; band++ {
		for caller, node := range order {
			if distance(caller) > band {
				break
			}
			for _, i := range m.out[node] {
				l := m.links[i]
				callee, shown := place[l.Callee]
				if !shown || max(distance(caller), distance(callee)) != band {
					continue
				}
				l.Caller, l.Callee = caller, callee
				t.Links = append(t.Links, l)
				if len(t.Links) == walkLinks {
					return
				}
			}
		}
	}
}
