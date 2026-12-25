// Package site exposes the investigation, settings and agent evidence interfaces.
package site

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"maps"
	"mime"
	"net/http"
	"os"
	"path/filepath"
	"slices"
	"time"

	"bloodhound/internal/ai"
	"bloodhound/internal/impact"
)

type Server struct {
	cfg, demo, dir string
	jobs           chan string
	mux            http.Handler
}

func New(ctx context.Context, cfg, demo, dir string, assets fs.FS) (*Server, error) {
	if (cfg == "") == (demo == "") || dir == "" {
		return nil, errors.New("請選擇一個站點設定或合成範例及私有報告目錄")
	}
	s := &Server{cfg: cfg, demo: demo, dir: dir, jobs: make(chan string, 128)}
	if err := os.MkdirAll(dir, 0700); err != nil {
		return nil, err
	}
	projects, err := s.config()
	if err != nil {
		return nil, err
	}
	api := http.NewServeMux()
	api.HandleFunc("GET /api/catalog", s.auth(s.catalog))
	api.HandleFunc("GET /api/graph", s.auth(s.graph))
	api.HandleFunc("GET /api/graph/internals", s.auth(s.internals))
	api.HandleFunc("POST /api/reports", s.auth(s.create))
	api.HandleFunc("GET /api/reports/{id}", s.auth(s.get))
	api.HandleFunc("GET /api/settings", s.auth(s.manage))
	api.HandleFunc("PUT /api/settings", s.auth(s.manage))
	api.HandleFunc("POST /api/settings/test", s.auth(s.manage))
	api.HandleFunc("POST /mcp/{project}", s.mcp)
	api.HandleFunc("GET /mcp/{project}", s.mcp)
	api.HandleFunc("DELETE /mcp/{project}", s.mcp)
	api.HandleFunc("POST /mcp/{project}/explore", s.explore)
	api.HandleFunc("GET /mcp/{project}/explore", s.explore)
	api.HandleFunc("DELETE /mcp/{project}/explore", s.explore)
	if assets != nil {
		api.Handle("GET /", http.FileServerFS(assets))
	}
	s.mux = http.NewCrossOriginProtection().Handler(api)
	pending := s.pending(projects)
	for range 4 {
		go s.worker(ctx)
	}
	// Take the initial snapshot before accepting submissions. A backlog must
	// not block the listener, which may also serve MCP for recovering tasks.
	go s.resume(ctx, pending)
	return s, nil
}
func (s *Server) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("Content-Security-Policy", "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'; form-action 'self'")
	r.Body = http.MaxBytesReader(w, r.Body, 512<<10)
	s.mux.ServeHTTP(w, r)
}
func respond(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(v)
}
func fail(w http.ResponseWriter, status int, msg string) {
	respond(w, status, map[string]string{"error": msg})
}
func parse(r *http.Request, out any) bool {
	mt, _, _ := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if mt != "application/json" {
		return false
	}
	d := json.NewDecoder(r.Body)
	d.DisallowUnknownFields()
	return d.Decode(out) == nil && d.Decode(new(any)) == io.EOF
}
func (s *Server) auth(handler func(http.ResponseWriter, *http.Request, identity)) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		a, ok := s.identify(r)
		if !ok {
			fail(w, 401, "請由站點登入並確認專案權限")
			return
		}
		handler(w, r, a)
	}
}
func scopeDefaults(p Project, scope *impact.Scope) {
	if scope.Environment == "" {
		scope.Environment = p.Environments[0]
	}
	if scope.At == "" {
		scope.At = time.Now().UTC().Format(time.RFC3339Nano)
	}
	if scope.Versions == nil {
		scope.Versions = map[string][]string{}
	}
}
func queryScope(w http.ResponseWriter, r *http.Request, p Project) (impact.Scope, bool) {
	q := r.URL.Query()
	scope := impact.Scope{Environment: q.Get("environment"), At: q.Get("at")}
	if v := q.Get("versions"); v != "" && json.Unmarshal([]byte(v), &scope.Versions) != nil {
		fail(w, 400, "候選版本格式錯誤")
		return scope, false
	}
	scopeDefaults(p, &scope)
	return scope, true
}
func (s *Server) catalog(w http.ResponseWriter, r *http.Request, a identity) {
	scope, ok := queryScope(w, r, a.p)
	if !ok {
		return
	}
	c, err := loadCatalog(r.Context(), a.p, a.user, scope, r.URL.Query().Get("query"))
	if err != nil {
		fail(w, 400, err.Error())
		return
	}
	modes := []string{}
	settings, err := s.settings(a.p)
	if err != nil {
		settings.DefaultMode = "off"
		c.Gaps = append(c.Gaps, "AI 設定目前無法使用")
	} else {
		for _, p := range settings.Providers {
			modes = append(modes, p.Mode)
		}
	}
	respond(w, 200, map[string]any{"project": a.p.ID, "user": a.user, "admin": a.admin, "demo": a.p.Demo,
		"environment": scope.Environment, "at": scope.At, "environments": a.p.Environments,
		"modes": modes, "defaultMode": settings.DefaultMode, "operations": c.Operations, "gaps": c.Gaps})
}
func (s *Server) manage(w http.ResponseWriter, r *http.Request, a identity) {
	if !a.admin {
		fail(w, 403, "僅專案管理者可設定判讀方式")
		return
	}
	switch r.Method {
	case "POST":
		var p ai.Provider
		if !parse(r, &p) {
			fail(w, 400, "請核對連線設定")
			return
		}
		v, err := a.p.authorize(p)
		if err != nil {
			fail(w, 400, err.Error())
			return
		}
		if err := ai.Test(r.Context(), v); err != nil {
			reason := "連線或回應驗證失敗，請核對端點及金鑰設定"
			var problem ai.Problem
			if errors.As(err, &problem) {
				reason = problem.Error()
			}
			fail(w, 502, reason)
			return
		}
		respond(w, 200, map[string]bool{"ok": true})
	case "PUT":
		var st Settings
		if !parse(r, &st) {
			fail(w, 400, "設定格式錯誤")
			return
		}
		st, err := a.p.checked(st)
		if err != nil {
			fail(w, 400, err.Error())
			return
		}
		if persist(filepath.Join(s.dir, a.p.ID, "settings.json"), st) != nil {
			fail(w, 500, "無法儲存設定")
			return
		}
		respond(w, 200, st)
	default:
		set, err := s.settings(a.p)
		if err != nil {
			fail(w, 500, "設定無法讀取，請核對站點允許清單")
			return
		}
		respond(w, 200, set)
	}
}

func (s *Server) create(w http.ResponseWriter, r *http.Request, a identity) {
	var req impact.Request
	if !parse(r, &req) {
		fail(w, 400, "變更案格式錯誤")
		return
	}
	scopeDefaults(a.p, &req.Scope)
	st, err := s.settings(a.p)
	if err != nil {
		st = Settings{DefaultMode: "off"}
	}
	if req.Mode == "" {
		req.Mode = st.DefaultMode
	}
	provider, ok := st.selectProvider(req.Mode)
	if !ok {
		fail(w, 400, "所選 AI 管道未啟用")
		return
	}
	cat, err := loadCatalog(r.Context(), a.p, a.user, req.Scope, "")
	if err != nil {
		fail(w, 400, err.Error())
		return
	}
	result, err := impact.Analyze(cat, req)
	if err != nil {
		fail(w, 400, err.Error())
		return
	}
	visible := versions(cat)
	pins := maps.Clone(visible)
	for service, vs := range req.Versions {
		pins[service] = slices.Clone(vs)
	}
	req.Versions = pins
	job := newRecord(a, req, result, provider)
	job.Visible = visible
	path := s.path(a.p.ID, job.Report.ID)
	if persist(path, job) != nil {
		fail(w, 500, "報告儲存失敗")
		return
	}
	if job.Report.AI.Status == "queued" {
		select {
		case s.jobs <- path:
		default:
			job.Report.AI.Status = "failed"
			if persist(path, job) != nil {
				fail(w, 500, "無法更新排程狀態")
				return
			}
		}
	}
	respondReport(w, r, job.Report)
}
func (s *Server) get(w http.ResponseWriter, r *http.Request, a identity) {
	rec, ok := s.authorized(r.Context(), a, r.PathValue("id"))
	if !ok {
		fail(w, 404, "找不到可讀的報告")
		return
	}
	respondReport(w, r, rec.Report)
}

// Only issue a validator for the public report, after authorization and
// evidence checks. It saves repeat transfers, never an authorization check.
func respondReport(w http.ResponseWriter, r *http.Request, data report) {
	var body bytes.Buffer
	if err := json.NewEncoder(&body).Encode(data); err != nil {
		fail(w, 500, "無法產生報告")
		return
	}
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("ETag", fmt.Sprintf(`"%x"`, sha256.Sum256(body.Bytes())))
	if r.Method == http.MethodPost {
		w.WriteHeader(http.StatusCreated)
		w.Write(body.Bytes())
		return
	}
	http.ServeContent(w, r, "report.json", time.Time{}, bytes.NewReader(body.Bytes()))
}

func persist(path string, v any) error {
	dir := filepath.Dir(path)
	if err := os.MkdirAll(dir, 0700); err != nil {
		return err
	}
	f, err := os.CreateTemp(dir, ".saving-*")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	err = json.NewEncoder(f).Encode(v)
	if err == nil {
		err = f.Sync()
	}
	closeErr := f.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	return os.Rename(f.Name(), path)
}

func (s *Server) path(project, id string) string {
	return filepath.Join(s.dir, project, "reports", id+".json")
}
func (s *Server) authorized(ctx context.Context, a identity, id string) (record, bool) {
	var rec record
	if !validID.MatchString(id) || readFile(s.path(a.p.ID, id), &rec) != nil ||
		rec.Report.ID != id || rec.Project != a.p.ID || rec.User != a.user {
		return record{}, false
	}
	if !checkEvidence(ctx, a, rec) {
		return record{}, false
	}
	return rec, true
}

func checkEvidence(ctx context.Context, a identity, rec record) bool {
	cat, err := loadCatalog(ctx, a.p, a.user, rec.Report.Request.Scope, "")
	if err != nil {
		return false
	}
	// Check every pinned operation and source again. A new release cannot silently
	// replace a stored path or expose evidence after its authorization was revoked.
	current, err := impact.Analyze(cat, rec.Report.Request)
	if err != nil {
		return false
	}
	available := versions(cat)
	for service, vs := range rec.Visible {
		if !slices.Equal(available[service], vs) {
			return false
		}
	}
	// Deployment gaps describe resolution at submission time. Replaying pinned
	// versions skips deployment lookup, so those warnings need not recur.
	stored := rec.Report.Result
	stored.Gaps, current.Gaps = nil, nil
	before, _ := json.Marshal(stored)
	after, _ := json.Marshal(current)
	return bytes.Equal(before, after)
}
