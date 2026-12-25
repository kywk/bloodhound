package site

import (
	"cmp"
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

func (m callModel) next(node, sign int) []int {
	links := m.out[node]
	if sign < 0 {
		links = m.in[node]
	}
	found := make([]int, len(links))
	for i, l := range links {
		if found[i] = m.links[l].Callee; sign < 0 {
			found[i] = m.links[l].Caller
		}
	}
	return found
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
	for step := 1; step <= depth; step++ {
		for _, side := range sides {
			var reached []int
			for _, node := range side.edge {
				for _, peer := range m.next(node, side.sign) {
					if side.seen[peer] {
						continue
					}
					if _, shown := levels[peer]; !shown {
						if len(levels) >= walkNodes {
							full = true
							continue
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
	more := false
	for _, side := range sides {
		for _, node := range side.edge {
			more = more || slices.ContainsFunc(m.next(node, side.sign), func(peer int) bool {
				_, shown := levels[peer]
				return !shown
			})
		}
	}

	t := trace{Nodes: make([]tracedNode, len(order)), Links: []graphLink{}, DepthLimited: more && !full}
	place := make(map[int]int, len(order))
	for i, node := range order {
		place[node] = i
		t.Nodes[i] = tracedNode{m.nodes[node], levels[node]}
	}
	for _, node := range order {
		for _, i := range m.out[node] {
			l := m.links[i]
			if callee, shown := place[l.Callee]; shown {
				l.Caller, l.Callee = place[node], callee
				t.Links = append(t.Links, l)
			}
		}
	}
	if len(t.Links) > walkLinks {
		rank := func(l graphLink) int {
			a, b := t.Nodes[l.Caller].Level, t.Nodes[l.Callee].Level
			return max(a, -a, b, -b)
		}
		slices.SortStableFunc(t.Links, func(a, b graphLink) int { return cmp.Compare(rank(a), rank(b)) })
		t.Links, full = t.Links[:walkLinks], true
	}
	t.SizeLimited = full
	return t
}
