package site

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"log"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"

	"bloodhound/internal/ai"
	"bloodhound/internal/impact"
)

var validID = regexp.MustCompile("^[a-f0-9]{32}$")

func randomID() string {
	b := make([]byte, 16)
	rand.Read(b)
	return hex.EncodeToString(b)
}

type judgement struct {
	Explanation  string   `json:"explanation,omitempty"`
	EvidenceIDs  []string `json:"evidenceIds,omitempty"`
	Verification []string `json:"verification,omitempty"`
}
type assessment struct {
	Status string `json:"status"`
	judgement
}
type report struct {
	ID      string         `json:"id"`
	Created time.Time      `json:"created"`
	Request impact.Request `json:"request"`
	impact.Result
	AI assessment `json:"ai"`
}

// The record is private. Neither agent capabilities nor credential references
// belong in the JSON returned by the reports endpoint.
type record struct {
	User, Project, Task, Grant string
	Visible                    map[string][]string
	Provider                   ai.Provider
	Report                     report
}

func newRecord(a identity, req impact.Request, result impact.Result, p ai.Provider) record {
	r := record{User: a.user, Project: a.p.ID, Provider: p, Report: report{
		ID: randomID(), Created: time.Now().UTC(), Request: req, Result: result, AI: assessment{Status: "off"},
	}}
	if req.Mode != "off" {
		r.Report.AI.Status = "queued"
		if len(result.Evidence) == 0 {
			r.Report.AI.Status = "no_evidence"
		}
	}
	if req.Mode == "a2a" && a.p.MCPKeyEnv != "" {
		r.Grant = randomID()
	}
	return r
}

// Agents read sentences and have a published input contract, so no codes go out.
func (r record) packet() json.RawMessage {
	data := map[string]any{"reportId": r.Report.ID, "operation": r.Report.Request.Operation,
		"version": r.Report.Request.Version, "changes": r.Report.Request.Changes,
		"paths": r.Report.WithoutCodes().Paths, "evidence": r.Report.Evidence, "gaps": r.Report.Gaps}
	if r.Grant != "" {
		data["mcpGrant"] = r.Grant
	}
	b, _ := json.Marshal(data)
	return b
}

func (r record) validate(raw json.RawMessage) assessment {
	invalid := assessment{Status: "invalid"}
	var j judgement
	if json.Unmarshal(raw, &j) != nil || strings.TrimSpace(j.Explanation) == "" || len(j.EvidenceIDs) == 0 ||
		len(j.Verification) < 1 || len(j.Verification) > 5 {
		return invalid
	}
	ids := map[string]bool{}
	for _, ref := range r.Report.Evidence {
		ids[ref.ID] = true
	}
	for _, id := range j.EvidenceIDs {
		if !ids[id] {
			return invalid
		}
		delete(ids, id)
	}
	for _, step := range j.Verification {
		if strings.TrimSpace(step) == "" {
			return invalid
		}
	}
	return assessment{Status: "ready", judgement: j}
}

func (s *Server) pending(cfg config) []string {
	var pending []string
	for _, p := range cfg.Projects {
		files, _ := filepath.Glob(filepath.Join(s.dir, p.ID, "reports", "*.json"))
		for _, file := range files {
			// Startup only needs the status. Workers load and revalidate the
			// full record before resuming; completed paths need no decoding.
			var r struct {
				Report struct {
					AI struct{ Status string }
				}
			}
			if readFile(file, &r) != nil || (r.Report.AI.Status != "running" && r.Report.AI.Status != "queued") {
				continue
			}
			pending = append(pending, file)
		}
	}
	return pending
}

func (s *Server) resume(ctx context.Context, pending []string) {
	for _, file := range pending {
		select {
		case s.jobs <- file:
		case <-ctx.Done():
			return
		}
	}
}
func (s *Server) worker(ctx context.Context) {
	for {
		select {
		case <-ctx.Done():
			return
		case path := <-s.jobs:
			s.run(ctx, path)
		}
	}
}

func (s *Server) canRun(ctx context.Context, r record) (ai.Provider, bool) {
	cfg, err := s.config()
	if err != nil {
		return ai.Provider{}, false
	}
	a, ok := cfg.lookup(r.Project, r.User)
	if !ok {
		return ai.Provider{}, false
	}
	st, err := s.settings(a.p)
	if err != nil {
		return ai.Provider{}, false
	}
	v, ok := st.selectProvider(r.Provider.Mode)
	prev := r.Provider
	prev.AllowPrivate = v.AllowPrivate
	if !ok || prev != v || !checkEvidence(ctx, a, r) {
		return ai.Provider{}, false
	}
	return v, true
}

func (s *Server) run(ctx context.Context, path string) {
	var r record
	if ctx.Err() != nil || readFile(path, &r) != nil || path != s.path(r.Project, r.Report.ID) {
		return
	}
	finish := func(a assessment) {
		r.Report.AI = a
		r.Grant = ""
		if persist(path, r) != nil {
			log.Print("無法保存 AI 判讀狀態")
		}
	}
	// Without a task ID only Corgi can look up the original message.
	lost := r.Report.AI.Status == "running" && r.Task == ""
	if lost && r.Provider.Mode != "corgi" {
		finish(assessment{Status: "uncertain"})
		return
	}
	if r.Report.AI.Status != "running" && r.Report.AI.Status != "queued" {
		return
	}
	v, ok := s.canRun(ctx, r)
	if !ok {
		finish(assessment{Status: "restricted"})
		return
	}
	r.Report.AI.Status = "running"
	if err := persist(path, r); err != nil {
		log.Print("判讀工作無法保存，未送件")
		return
	}
	save := func(task string) error {
		r.Task = task
		return persist(path, r)
	}
	var raw json.RawMessage
	var err error
	if lost {
		raw, err = ai.Recover(ctx, v, r.Report.ID, save)
	} else {
		raw, err = ai.Run(ctx, v, r.Report.ID, r.packet(), r.Task, save)
	}
	// On shutdown, keep any work that the next start can look up.
	if ctx.Err() != nil && (r.Task != "" || v.Mode == "corgi") {
		return
	}
	switch {
	case errors.Is(err, ai.ErrReceipt):
		finish(assessment{Status: "invalid"})
	case errors.Is(err, ai.ErrRejected):
		finish(assessment{Status: "rejected"})
	case errors.Is(err, ai.ErrCanceled):
		finish(assessment{Status: "canceled"})
	case errors.Is(err, ai.ErrUncertain):
		finish(assessment{Status: "uncertain"})
	case err != nil:
		finish(assessment{Status: "failed"})
	default:
		if _, ok := s.canRun(ctx, r); !ok {
			finish(assessment{Status: "restricted"})
			return
		}
		finish(r.validate(raw))
	}
}

func (s *Server) agentRecord(ctx context.Context, p Project, id, grant string) (record, bool) {
	var r record
	if !validID.MatchString(id) || !validID.MatchString(grant) || readFile(s.path(p.ID, id), &r) != nil ||
		r.Project != p.ID || r.Report.ID != id || r.Grant != grant || r.Report.AI.Status != "running" ||
		r.Report.Request.Mode != "a2a" || os.Getenv(p.MCPKeyEnv) == "" {
		return record{}, false
	}
	_, ok := s.canRun(ctx, r)
	return r, ok
}
