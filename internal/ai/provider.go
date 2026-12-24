// Package ai sends an authorized report packet to one configured provider.
// Rudy owns the wire protocols. The caller owns persistence, access checks and
// evidence verification.
package ai

import (
	"context"
	"errors"
	"net/netip"
	"net/url"
	"regexp"
	"strings"
	"time"

	"github.com/kywk/rudy"
	"github.com/kywk/rudy/corgi"
	"github.com/kywk/rudy/runner"
)

type Provider struct {
	Mode         string `json:"mode"`
	URL          string `json:"url"`
	Model        string `json:"model"`
	KeyEnv       string `json:"keyEnv"`
	Project      string `json:"project"`
	Alias        string `json:"alias"`
	Timeout      int    `json:"timeout"` // Seconds for the whole operation. Zero defaults to 60.
	AllowPrivate bool   `json:"-"`       // Set only after the site approves this exact HTTPS URL and key.
}

// Problem is a connection test failure with fixed text that is safe to show.
type Problem string

func (p Problem) Error() string { return string(p) }

var (
	envName = regexp.MustCompile(`^[A-Za-z_][A-Za-z_0-9]*$`)
	segment = regexp.MustCompile(`^[A-Za-z0-9_~-][A-Za-z0-9._~-]{0,255}$`)

	// CIDRs, not host names: a host entry would also admit loopback addresses.
	loopback = []string{"127.0.0.0/8", "::1/128"}
	private  = []string{"10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7"}
)

// Validate checks configuration without reading secrets or making requests.
func Validate(p Provider) error {
	_, err := p.source()
	return err
}

// Test checks the connection without inference or creating a task.
func Test(ctx context.Context, p Provider) error {
	source, err := p.source()
	if err != nil {
		return err
	}
	ctx, cancel := context.WithTimeout(ctx, p.limit())
	defer cancel()
	if p.Mode == "corgi" {
		return testCorgi(ctx, source)
	}
	err = runner.Runner{}.CheckConnection(ctx, source)
	missing := errors.Is(err, rudy.UnsupportedCapability)
	switch {
	case p.Mode == "llm" && missing:
		return Problem("端點未提供模型清單，無法在不推論的情況下確認連線")
	case p.Mode == "a2a" && (missing || errors.Is(err, rudy.EndpointDenied)):
		// Submissions never read the card, so the agent may still be usable.
		return Problem("找不到與設定網址相符的 A2A 1.0 HTTP+JSON Agent 名片，無法在不派工的情況下確認連線")
	}
	return err
}

// testCorgi checks the alias, its status, the signed card, the destination and
// that a contract is published. A project check alone would miss these.
func testCorgi(ctx context.Context, source rudy.Source) error {
	client, err := corgi.New(source)
	if err != nil {
		return err
	}
	resolved, err := client.Resolve(ctx)
	switch {
	case errors.Is(err, rudy.UnsupportedCapability):
		return Problem("發布目標不支援 A2A 1.0 或執行回條")
	case err != nil:
		return Problem("無法確認發布目標，請核對 Project 是否為正式 ID（不可用 slug）、發布別名與狀態、端點及金鑰設定")
	case resolved.Agent.InputSchema == nil:
		return Problem("發布目標沒有輸入契約，請先在 Corgi 設定")
	}
	return nil
}

func (p Provider) limit() time.Duration {
	if p.Timeout == 0 {
		return time.Minute
	}
	return time.Duration(p.Timeout) * time.Second
}

// source converts the stored settings. It grants no more than the site approved.
func (p Provider) source() (rudy.Source, error) {
	invalid := errors.New("無效的服務基底網址")
	u, err := url.Parse(p.URL)
	if err != nil || len(p.URL) > 2048 || u.String() != p.URL {
		return rudy.Source{}, invalid
	}
	// Existing settings may hold a fully qualified host, which Rudy rejects.
	if name := u.Hostname(); strings.HasSuffix(name, ".") {
		u.Host = strings.Replace(u.Host, name, strings.TrimSuffix(name, "."), 1)
	}
	base := strings.TrimSuffix(u.String(), "/")
	if path := strings.TrimSuffix(u.EscapedPath(), "/"); path != "" {
		for _, part := range strings.Split(path[1:], "/") {
			if !segment.MatchString(part) {
				return rudy.Source{}, invalid
			}
		}
	}
	if p.Timeout < 0 || p.Timeout > 3600 {
		return rudy.Source{}, errors.New("逾時須為 0 至 3600 秒")
	}
	if p.KeyEnv != "" && !envName.MatchString(p.KeyEnv) {
		return rudy.Source{}, errors.New("金鑰環境變數名稱無效")
	}
	limit := p.limit()
	s := rudy.Source{
		ID: p.Mode, Version: "1", Endpoint: base, CredentialRef: p.KeyEnv,
		// One deadline covers the whole operation, so no step ends earlier.
		Timeouts: rudy.Timeouts{Discover: limit, Query: limit, Inference: limit, Send: limit},
		Network:  rudy.NetworkPolicy{MaxResponseBytes: maxBody},
		Runtime:  rudy.Runtime{Credentials: rudy.EnvResolver{}},
	}
	switch p.Mode {
	case "llm":
		if strings.TrimSpace(p.Model) == "" {
			return rudy.Source{}, errors.New("模型名稱無效")
		}
		s.Kind, s.Protocol, s.Model = rudy.SourceModel, rudy.ChatCompletions, strings.TrimSpace(p.Model)
		s.Capabilities = []rudy.Capability{rudy.CapabilityJSONObject}
		s.Endpoint += "/v1"
	case "a2a":
		s.Kind, s.Protocol = rudy.SourceAgent, rudy.A2AHTTPJSON
	case "corgi":
		if !segment.MatchString(p.Project) || !segment.MatchString(p.Alias) || p.KeyEnv == "" {
			return rudy.Source{}, errors.New("Corgi 需要有效的 Project、發布別名與金鑰環境變數")
		}
		s.Kind, s.Corgi = rudy.SourceCorgi, &rudy.CorgiConfig{ProjectID: p.Project, Alias: p.Alias}
	default:
		return rudy.Source{}, errors.New("未知的判讀管道")
	}
	ip, _ := netip.ParseAddr(u.Hostname())
	switch local := strings.EqualFold(u.Hostname(), "localhost") || ip.IsLoopback(); {
	case local && u.Scheme == "http":
		s.Network.PrivateHTTPEndpoints = []string{s.Endpoint}
		if p.Mode == "a2a" {
			// Read by Test only.
			s.Network.PrivateHTTPEndpoints = append(s.Network.PrivateHTTPEndpoints, "http://"+u.Host+"/.well-known/agent-card.json")
		}
	case local:
		s.Network.Allowlist = loopback
	case p.AllowPrivate:
		s.Network.Allowlist = private
	}
	if s.Validate() != nil {
		return rudy.Source{}, invalid
	}
	return s, nil
}
