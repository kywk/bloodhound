package ai

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptrace"
	"net/netip"
	"net/url"
	"os"
	"strconv"
	"strings"
	"sync/atomic"
	"syscall"
	"time"
	"unicode/utf8"
)

const maxBody = 2 << 20

func localHost(name string) bool {
	ip, _ := netip.ParseAddr(name)
	return strings.EqualFold(name, "localhost") || ip.IsLoopback()
}

func allowedIP(ip netip.Addr, local, allowPrivate bool) bool {
	ip = ip.Unmap()
	if local {
		return ip.IsLoopback()
	}
	return ip.IsGlobalUnicast() && (allowPrivate || !ip.IsPrivate()) &&
		!netip.MustParsePrefix("100.64.0.0/10").Contains(ip)
}

func validBase(raw string, allowPrivate bool) bool {
	if len(raw) > 2048 || strings.ContainsAny(raw, "?#%\\") {
		return false
	}
	u, err := url.Parse(raw)
	if err != nil || u.User != nil || u.Hostname() == "" || u.String() != raw || strings.HasSuffix(u.Host, ":") {
		return false
	}
	local := localHost(u.Hostname())
	if u.Scheme != "https" && !(local && u.Scheme == "http") {
		return false
	}
	if ip, err := netip.ParseAddr(u.Hostname()); err == nil && !allowedIP(ip, local, allowPrivate) {
		return false
	}
	if u.Port() != "" {
		if port, err := strconv.ParseUint(u.Port(), 10, 16); err != nil || port == 0 {
			return false
		}
	}
	if u.Path != "" && u.Path != "/" {
		for _, part := range strings.Split(strings.TrimSuffix(u.Path[1:], "/"), "/") {
			if !segment.MatchString(part) {
				return false
			}
		}
	}
	return true
}

type client struct {
	p         Provider
	base, key string
	agentPath string // Relative to the pinned Gateway, only for Corgi.
	ctx       context.Context
	cancel    context.CancelFunc
	http      *http.Client
}

func connect(ctx context.Context, p Provider) (*client, error) {
	if err := Validate(p); err != nil {
		return nil, err
	}
	c := &client{p: p, base: strings.TrimSuffix(p.URL, "/")}
	if p.KeyEnv != "" {
		c.key = os.Getenv(p.KeyEnv)
		if len(c.key) == 0 || len(c.key) > 8192 || strings.IndexFunc(c.key, func(r rune) bool { return r < 33 || r > 126 }) >= 0 {
			return nil, errors.New("未設定有效的服務金鑰")
		}
	}
	if p.Timeout == 0 {
		p.Timeout = 60
	}
	timeout := time.Duration(p.Timeout) * time.Second
	c.ctx, c.cancel = context.WithTimeout(ctx, timeout)
	u, _ := url.Parse(c.base)
	local := localHost(u.Hostname())
	// Check each resolved address at dial time, including after DNS changes.
	dialer := &net.Dialer{Timeout: timeout, Control: func(_, address string, _ syscall.RawConn) error {
		addr, err := netip.ParseAddrPort(address)
		if err != nil || !allowedIP(addr.Addr(), local, p.AllowPrivate) {
			return errors.New("拒絕連線至未信任的位址")
		}
		return nil
	}}
	c.http = &http.Client{
		Transport:     &http.Transport{DialContext: dialer.DialContext, MaxResponseHeaderBytes: 64 << 10},
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	}
	return c, nil
}

func (c *client) close() {
	c.cancel()
	c.http.CloseIdleConnections()
}

// Only POST can create work. Never expose request URLs, response bodies, or
// transport errors, which may contain authorization or report data.
func (c *client) request(path string, body any, a2a bool, out any, extra ...http.Header) (http.Header, error) {
	if a2a && c.p.Mode == "corgi" {
		path = c.agentPath + "/http/v1" + path
	}
	method := http.MethodGet
	var data []byte
	if body != nil {
		method = http.MethodPost
		var err error
		data, err = json.Marshal(body)
		if err != nil || len(data) > maxBody {
			return nil, errors.New("送件格式或大小不符")
		}
	}
	var connected atomic.Bool
	trace := &httptrace.ClientTrace{GotConn: func(httptrace.GotConnInfo) { connected.Store(true) }}
	req, err := http.NewRequestWithContext(httptrace.WithClientTrace(c.ctx, trace), method, c.base+path, bytes.NewReader(data))
	if err != nil {
		return nil, errors.New("無效的服務請求")
	}
	req.GetBody = nil
	if c.key != "" {
		req.Header.Set("Authorization", "Bearer "+c.key)
	}
	media := "application/json"
	if a2a {
		media = "application/a2a+json"
		req.Header.Set("A2A-Version", "1.0")
	}
	if body != nil {
		req.Header.Set("Content-Type", media)
	}
	for _, headers := range extra {
		for k, v := range headers {
			req.Header[k] = v
		}
	}
	res, err := c.http.Do(req)
	if err != nil {
		return nil, c.interrupted(body != nil && connected.Load(), errors.New("服務連線失敗"))
	}
	defer res.Body.Close()
	if res.StatusCode < 200 || res.StatusCode >= 300 {
		err := fmt.Errorf("服務回傳 HTTP %d", res.StatusCode)
		if body != nil && (res.StatusCode >= 500 || res.StatusCode == http.StatusRequestTimeout) {
			return nil, errors.Join(ErrUncertain, err)
		}
		return nil, err
	}
	raw, err := io.ReadAll(io.LimitReader(res.Body, maxBody+1))
	if err != nil || len(raw) > maxBody || !utf8.Valid(raw) || json.Unmarshal(raw, out) != nil {
		return nil, c.interrupted(body != nil, errors.New("服務回應不完整、過大或格式錯誤"))
	}
	return res.Header, nil
}

func (c *client) interrupted(uncertain bool, err error) error {
	if c.ctx.Err() != nil {
		err = c.ctx.Err()
	}
	if uncertain {
		return errors.Join(ErrUncertain, err)
	}
	return err
}
