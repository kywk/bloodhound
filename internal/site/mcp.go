package site

import (
	"context"
	"errors"
	"net/http"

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
	fail(w, 401, "需要獨立的 Agent 憑證")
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
	return mcp.NewStreamableHTTPHandler(func(*http.Request) *mcp.Server { return server },
		&mcp.StreamableHTTPOptions{Stateless: true, JSONResponse: true})
}
