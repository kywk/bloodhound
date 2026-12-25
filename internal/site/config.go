package site

import (
	"crypto/subtle"
	"errors"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"

	"bloodhound/internal/ai"
)

type Project struct {
	ID           string            `json:"id"`
	Readers      map[string]string `json:"readers"`
	Environments []string          `json:"environments"`
	Sources      []string          `json:"sources"`
	Adapter      []string          `json:"adapter"`
	MCPKeyEnv    string            `json:"mcpKeyEnv"`
	Explorer     *Explorer         `json:"explorer,omitempty"`
	Destinations []Destination     `json:"destinations"`
	Settings     Settings          `json:"settings"`
	Demo         bool              `json:"-"`
}

// Explorer lets an Agent query call relations as one existing reader.
type Explorer struct {
	KeyEnv string `json:"keyEnv"`
	User   string `json:"user"`
}
type Destination struct {
	Mode    string `json:"mode"`
	URL     string `json:"url"`
	KeyEnv  string `json:"keyEnv"`
	Project string `json:"project,omitempty"`
	Alias   string `json:"alias,omitempty"`
	Private bool   `json:"private"`
}
type Settings struct {
	DefaultMode string        `json:"defaultMode"`
	Providers   []ai.Provider `json:"providers"`
}
type config struct {
	ProxyKeyEnv string    `json:"proxyKeyEnv"`
	Projects    []Project `json:"projects"`
}

var projectID = regexp.MustCompile("^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")

func (s *Server) config() (config, error) {
	if s.demo != "" {
		return config{Projects: []Project{{
			ID: "demo", Readers: map[string]string{"demo": "admin"}, Environments: []string{"demo"},
			Sources: []string{s.demo}, Demo: true,
		}}}, nil
	}
	var cfg config
	if err := readFile(s.cfg, &cfg); err != nil {
		return cfg, err
	}
	seen := map[string]bool{}
	for _, p := range cfg.Projects {
		if !projectID.MatchString(p.ID) || seen[p.ID] || len(p.Environments) == 0 || len(p.Readers) == 0 ||
			len(p.Sources)+len(p.Adapter) == 0 || p.MCPKeyEnv != "" && p.MCPKeyEnv == cfg.ProxyKeyEnv {
			return cfg, errors.New("invalid project configuration")
		}
		seen[p.ID] = true
	}
	if !cfg.explorersIsolated() {
		return cfg, errors.New("explorer needs its own key")
	}
	if len(seen) == 0 || os.Getenv(cfg.ProxyKeyEnv) == "" {
		return cfg, errors.New("missing projects or proxy key")
	}
	return cfg, nil
}

// An unknown user is not a configuration error: removing a reader must close
// that explorer without stopping the site.
func (c config) explorersIsolated() bool {
	used := map[string]bool{"": true, c.ProxyKeyEnv: true}
	for _, p := range c.Projects {
		used[p.MCPKeyEnv] = true
		for _, d := range p.Destinations {
			used[d.KeyEnv] = true
		}
	}
	for _, p := range c.Projects {
		if p.Explorer == nil {
			continue
		}
		if used[p.Explorer.KeyEnv] {
			return false
		}
		used[p.Explorer.KeyEnv] = true
	}
	return true
}

func bearer(r *http.Request, env string) bool {
	key := os.Getenv(env)
	return key != "" && subtle.ConstantTimeCompare([]byte(r.Header.Get("Authorization")), []byte("Bearer "+key)) == 1
}

type identity struct {
	p     Project
	user  string
	admin bool
}

func (s *Server) identify(r *http.Request) (identity, bool) {
	cfg, err := s.config()
	if err != nil {
		return identity{}, false
	}
	if s.demo != "" {
		return identity{cfg.Projects[0], "demo", true}, true
	}
	if !bearer(r, cfg.ProxyKeyEnv) {
		return identity{}, false
	}
	return cfg.lookup(r.Header.Get("X-Bloodhound-Project"), r.Header.Get("X-Bloodhound-User"))
}
func (c config) lookup(project, user string) (identity, bool) {
	for _, p := range c.Projects {
		if p.ID == project && user != "" {
			role := p.Readers[user]
			return identity{p, user, role == "admin"}, role == "reader" || role == "admin"
		}
	}
	return identity{}, false
}

func (p Project) authorize(v ai.Provider) (ai.Provider, error) {
	for _, d := range p.Destinations {
		if d.Mode == v.Mode && d.KeyEnv == v.KeyEnv && d.Project == v.Project && d.Alias == v.Alias &&
			strings.TrimRight(v.URL, "/") == strings.TrimRight(d.URL, "/") {
			v.AllowPrivate = d.Private
			return v, ai.Validate(v)
		}
	}
	return v, errors.New("端點、模式或金鑰參照不在專案允許清單內")
}
func (p Project) checked(set Settings) (Settings, error) {
	if set.DefaultMode == "" {
		set.DefaultMode = "off"
	}
	if set.Providers == nil {
		set.Providers = []ai.Provider{}
	}
	seen := map[string]bool{"off": true}
	for i, v := range set.Providers {
		if seen[v.Mode] {
			return set, errors.New("管道不可重複")
		}
		seen[v.Mode] = true
		var err error
		set.Providers[i], err = p.authorize(v)
		if err != nil {
			return set, err
		}
	}
	if !seen[set.DefaultMode] {
		return set, errors.New("預設管道尚未啟用")
	}
	return set, nil
}
func (s *Server) settings(p Project) (Settings, error) {
	set := p.Settings
	var stored Settings
	err := readFile(filepath.Join(s.dir, p.ID, "settings.json"), &stored)
	if err == nil {
		set = stored
	} else if !os.IsNotExist(err) {
		return Settings{}, err
	}
	return p.checked(set)
}
func (set Settings) selectProvider(mode string) (ai.Provider, bool) {
	if mode == "off" {
		return ai.Provider{Mode: "off"}, true
	}
	i := slices.IndexFunc(set.Providers, func(v ai.Provider) bool { return v.Mode == mode })
	if i < 0 {
		return ai.Provider{}, false
	}
	return set.Providers[i], true
}
