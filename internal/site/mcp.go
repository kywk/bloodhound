package site

import (
	"context"
	"errors"
	"net/http"
	"slices"

	"bloodhound/internal/impact"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

type evidenceQuery struct {
	ReportID   string `json:"reportId"`
	Grant      string `json:"mcpGrant"`
	EvidenceID string `json:"evidenceId,omitempty"`
}

func (s *Server) mcp(w http.ResponseWriter, r *http.Request) {
	cfg, err := s.config()
	if err == nil {
		for _, p := range cfg.Projects {
			if p.ID == r.PathValue("project") && bearer(r, p.MCPKeyEnv) {
				s.agentServer(p).ServeHTTP(w, r)
				return
			}
		}
	}
	fail(w, 401, agentKeyRequired)
}

func (s *Server) agentServer(p Project) http.Handler {
	server := mcp.NewServer(&mcp.Implementation{Name: "bloodhound", Version: "1.0.0"}, nil)
	mcp.AddTool(server, &mcp.Tool{
		Name:        "read_impact_evidence",
		Description: "依 A2A 任務中的 reportId、mcpGrant 讀取該案證據。可指定 evidenceId。只於本次工作執行中有效。",
		Annotations: &mcp.ToolAnnotations{ReadOnlyHint: true},
	}, func(ctx context.Context, _ *mcp.CallToolRequest, q evidenceQuery) (*mcp.CallToolResult, any, error) {
		rec, ok := s.agentRecord(ctx, p, q.ReportID, q.Grant)
		if ok {
			if q.EvidenceID == "" {
				return nil, map[string]any{"evidence": rec.Report.Evidence}, nil
			}
			for _, e := range rec.Report.Evidence {
				if e.ID == q.EvidenceID {
					return nil, e, nil
				}
			}
		}
		return nil, nil, errors.New("找不到可讀證據")
	})
	return serveMCP(server)
}

func serveMCP(server *mcp.Server) http.Handler {
	return mcp.NewStreamableHTTPHandler(func(*http.Request) *mcp.Server { return server },
		&mcp.StreamableHTTPOptions{Stateless: true, JSONResponse: true})
}

const searchLimit = 50

type searchQuery struct {
	Query       string `json:"query" jsonschema:"以空白分隔的關鍵字，須全部符合操作識別碼、名稱、服務、模組或版本。空字串列出全部"`
	Environment string `json:"environment,omitempty" jsonschema:"環境，省略時採專案預設"`
	At          string `json:"at,omitempty" jsonschema:"含時區的 RFC 3339 時間，省略時為現在"`
}

type traceQuery struct {
	Operation   string `json:"operation" jsonschema:"search_operations 回傳的 id"`
	Version     string `json:"version" jsonschema:"search_operations 回傳的 version"`
	Direction   string `json:"direction,omitempty" jsonschema:"callers 為呼叫端，callees 為被呼叫端，both 為兩者。省略時為 both"`
	Depth       int    `json:"depth,omitempty" jsonschema:"走訪層數 1 至 8，省略時為 3"`
	Environment string `json:"environment,omitempty" jsonschema:"沿用 search_operations 回傳的 environment"`
	At          string `json:"at,omitempty" jsonschema:"沿用 search_operations 回傳的 at，以查看同一時間點"`
}

type foundOperation struct {
	graphNode
	Callers int `json:"callers"`
	Callees int `json:"callees"`
}

func (s *Server) explore(w http.ResponseWriter, r *http.Request) {
	cfg, err := s.config()
	if err == nil {
		for _, p := range cfg.Projects {
			if p.ID != r.PathValue("project") || p.Explorer == nil || !bearer(r, p.Explorer.KeyEnv) {
				continue
			}
			if a, ok := cfg.lookup(p.ID, p.Explorer.User); ok {
				explorerServer(a).ServeHTTP(w, r)
				return
			}
		}
	}
	fail(w, 401, explorerKeyNeeded)
}

// Every call reads the catalog again as the bound reader, so a withdrawn
// permission applies to the next question.
func explorerServer(a identity) http.Handler {
	load := func(ctx context.Context, environment, at string) (callModel, impact.Scope, []string, error) {
		scope := impact.Scope{Environment: environment, At: at}
		scopeDefaults(a.p, &scope)
		c, err := loadCatalog(ctx, a.p, a.user, scope, "")
		if err != nil {
			return callModel{}, scope, nil, err
		}
		nodes, links, gaps := callGraph(c)
		return newCallModel(nodes, links), scope, gaps.Gaps, nil
	}
	server := mcp.NewServer(&mcp.Implementation{Name: "bloodhound-explorer", Version: "1.0.0"}, nil)
	mcp.AddTool(server, &mcp.Tool{
		Name:        "search_operations",
		Description: "搜尋可讀的 API、SAP 函式與前端功能，最多回傳 50 筆，total 為符合總數。callers 與 callees 是直接對端數。gaps 列出缺少的資料。",
		Annotations: &mcp.ToolAnnotations{ReadOnlyHint: true},
	}, func(ctx context.Context, _ *mcp.CallToolRequest, q searchQuery) (*mcp.CallToolResult, any, error) {
		m, scope, gaps, err := load(ctx, q.Environment, q.At)
		if err != nil {
			return nil, nil, err
		}
		found := m.search(q.Query)
		operations := []foundOperation{}
		for _, i := range found[:min(searchLimit, len(found))] {
			operations = append(operations, foundOperation{m.nodes[i], m.peers(m.in[i]), m.peers(m.out[i])})
		}
		return nil, map[string]any{"environment": scope.Environment, "at": scope.At,
			"total": len(found), "operations": operations, "gaps": gaps}, nil
	})
	mcp.AddTool(server, &mcp.Tool{
		Name: "trace_calls",
		Description: "從一個操作版本追查跨服務呼叫關係。links 的 caller 與 callee 是 nodes 的索引，level 負值為呼叫端、正值為被呼叫端。" +
			"basis 為 call 表示有呼叫位置，inferred 表示推論，須再查證。depthLimited 或 sizeLimited 為 true 時仍有未列出的關係。" +
			"沒有線不代表沒有呼叫，回答時應一併說明 gaps。",
		Annotations: &mcp.ToolAnnotations{ReadOnlyHint: true},
	}, func(ctx context.Context, _ *mcp.CallToolRequest, q traceQuery) (*mcp.CallToolResult, any, error) {
		if q.Direction == "" {
			q.Direction = "both"
		}
		if q.Depth == 0 {
			q.Depth = walkDefault
		}
		if !slices.Contains([]string{"both", "callers", "callees"}, q.Direction) || q.Depth < 1 || q.Depth > walkDepth {
			return nil, nil, errors.New("direction 須為 both、callers 或 callees，depth 須為 1 至 8")
		}
		m, scope, gaps, err := load(ctx, q.Environment, q.At)
		if err != nil {
			return nil, nil, err
		}
		start := slices.IndexFunc(m.nodes, func(n graphNode) bool { return n.ID == q.Operation && n.Version == q.Version })
		if start < 0 {
			return nil, nil, errors.New("目前範圍內找不到可讀的操作版本")
		}
		return nil, struct {
			Environment string `json:"environment"`
			At          string `json:"at"`
			trace
			Gaps []string `json:"gaps"`
		}{scope.Environment, scope.At, m.walk(start, q.Direction, q.Depth), gaps}, nil
	})
	return serveMCP(server)
}
