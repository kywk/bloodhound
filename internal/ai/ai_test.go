package ai

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"slices"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"github.com/kywk/rudy"
	"github.com/kywk/rudy/rudytest"
)

const (
	packetJSON = `{"reportId":"report-1","changes":[],"paths":[],"evidence":[{"id":"e1"}]}`
	answerJSON = `{"evidenceIds":["e1"],"explanation":"check mapping","verification":["replay"]}`
)

func bind(t *testing.T, s *rudytest.Server, mode string) Provider {
	t.Helper()
	source := s.Source()
	key, err := source.Runtime.Credentials.Resolve(t.Context(), source.CredentialRef)
	if err != nil {
		t.Fatal(err)
	}
	t.Setenv("TEST_KEY", key)
	p := Provider{Mode: mode, URL: strings.TrimSuffix(source.Endpoint, "/v1"), KeyEnv: "TEST_KEY", Model: "demo", Timeout: 5}
	if source.Corgi != nil {
		p.Project, p.Alias = source.Corgi.ProjectID, source.Corgi.Alias
	}
	return p
}

func done(working int) rudytest.TaskReply {
	return rudytest.TaskReply{Data: json.RawMessage(answerJSON), Working: working}
}

type store struct{ ids []string }

func (s *store) save(id string) error { s.ids = append(s.ids, id); return nil }

func run(t *testing.T, p Provider, existing string, s *store) (json.RawMessage, error) {
	t.Helper()
	return Run(t.Context(), p, "m1", json.RawMessage(packetJSON), existing, s.save)
}

func handler(t *testing.T, h http.HandlerFunc) string {
	t.Helper()
	s := httptest.NewServer(h)
	t.Cleanup(s.Close)
	return s.URL
}

func TestValidate(t *testing.T) {
	for _, address := range []string{
		"ftp://agent.example", "http://agent.example", "https://token@agent.example",
		"https://agent.example/?key=test", "https://agent.example/#x", "https://agent.example/../go",
		"https://agent.example/%2f", "https://agent.example:65536", "https://0.0.0.0",
		"https://169.254.169.254", "https://100.64.0.1", "https://[fe80::1]", "http://10.1.0.1",
	} {
		if Validate(Provider{Mode: "a2a", URL: address, AllowPrivate: true}) == nil {
			t.Errorf("accepted %s", address)
		}
	}
	for _, address := range []string{"https://10.1.0.1", "https://[fd00::2]", "https://192.168.1.2"} {
		p := Provider{Mode: "a2a", URL: address}
		if Validate(p) == nil {
			t.Error("private IP accepted by default")
		}
		p.AllowPrivate = true
		if err := Validate(p); err != nil {
			t.Error(err)
		}
		data, _ := json.Marshal(p)
		var copy Provider
		if json.Unmarshal(data, &copy) != nil || copy.AllowPrivate {
			t.Error("private permission persisted")
		}
	}
	for _, p := range []Provider{
		{Mode: "other"}, {Mode: "llm"}, {Mode: "a2a", Timeout: -1}, {Mode: "a2a", KeyEnv: "inline-key"},
		{Mode: "corgi", Project: "demo", Alias: "../path", KeyEnv: "TEST_KEY"},
		{Mode: "corgi", Project: "demo", Alias: "bot"},
	} {
		p.URL = "https://agent.example/gateway/"
		if Validate(p) == nil {
			t.Errorf("accepted %+v", p)
		}
	}
	for _, address := range []string{"http://localhost:8080/v1", "https://127.0.0.1", "http://[::1]:80", "https://agent.example/gw/"} {
		if err := Validate(Provider{Mode: "a2a", URL: address}); err != nil {
			t.Error(address, err)
		}
	}
}

// A private approval must not reach loopback through a public host name.
func TestPrivateApprovalExcludesLoopback(t *testing.T) {
	source, err := Provider{Mode: "a2a", URL: "https://agent.example", AllowPrivate: true}.source()
	if err != nil || slices.Contains(source.Network.Allowlist, "agent.example") || slices.Contains(source.Network.Allowlist, loopback[0]) {
		t.Fatal(source.Network, err)
	}
}

func TestModel(t *testing.T) {
	m := rudytest.NewModel(t, rudy.ChatCompletions)
	p := bind(t, m.Server, "llm")
	if err := Test(t.Context(), p); err != nil || m.Count(rudytest.Models) != 1 || m.Count(rudytest.Inference) != 0 {
		t.Fatal("the connection test must not run inference", err)
	}
	m.Reply(rudytest.ModelReply{Text: answerJSON}, rudytest.ModelReply{Refusal: "no"}, rudytest.ModelReply{Text: "not JSON"})
	got, err := run(t, p, "", new(store))
	if err != nil || string(got) != answerJSON {
		t.Fatal(string(got), err)
	}
	var body struct {
		Model    string
		Messages []struct{ Role, Content string }
		Format   struct{ Type string } `json:"response_format"`
	}
	sent := m.Requests(rudytest.Inference)[0]
	if json.Unmarshal(sent.Body, &body) != nil || body.Model != "demo" || body.Format.Type != "json_object" ||
		len(body.Messages) != 2 || body.Messages[0].Content != instructions || body.Messages[1].Content != packetJSON {
		t.Fatal(string(sent.Body))
	}
	for range 2 {
		if _, err := run(t, p, "", new(store)); !errors.Is(err, errResult) {
			t.Fatal(err)
		}
	}
	if m.Count(rudytest.Inference) != 3 {
		t.Fatal("unexpected inference count")
	}
}

func TestModelListUnsupported(t *testing.T) {
	var calls atomic.Int32
	base := handler(t, func(w http.ResponseWriter, r *http.Request) {
		if calls.Add(1); r.Method != "GET" {
			t.Error("must not run inference")
		}
		http.NotFound(w, r)
	})
	var problem Problem
	if err := Test(t.Context(), Provider{Mode: "llm", URL: base, Model: "demo"}); !errors.As(err, &problem) || calls.Load() != 1 {
		t.Fatal(err)
	}
}

func TestModelWithoutFinishReasonIsUncertain(t *testing.T) {
	var calls atomic.Int32
	base := handler(t, func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		io.WriteString(w, `{"choices":[{"message":{"content":"{}"}}]}`)
	})
	if _, err := run(t, Provider{Mode: "llm", URL: base, Model: "demo"}, "", new(store)); !errors.Is(err, ErrUncertain) || calls.Load() != 1 {
		t.Fatal(err)
	}
}

func TestAgent(t *testing.T) {
	a := rudytest.NewAgent(t, rudy.A2AHTTPJSON)
	p := bind(t, a.Server, "a2a")
	if err := Test(t.Context(), p); err != nil || len(a.Requests()) != 1 || a.Count(rudytest.Card) != 1 {
		t.Fatal("the connection test must only read the card", err)
	}
	a.Reply(rudytest.TaskReply{Message: answerJSON}, done(1))
	saved := new(store)
	for range 2 {
		got, err := run(t, p, "", saved)
		if err != nil || string(got) != answerJSON {
			t.Fatal(string(got), err)
		}
	}
	if !slices.Equal(saved.ids, a.TaskIDs()) || len(saved.ids) != 1 {
		t.Fatal(saved.ids)
	}
	var body struct {
		Message struct {
			MessageID, Role string
			Parts           []struct{ Data json.RawMessage }
		}
	}
	sent := a.Requests(rudytest.Send)[0]
	if json.Unmarshal(sent.Body, &body) != nil || body.Message.MessageID != "m1" || body.Message.Role != "ROLE_USER" ||
		len(body.Message.Parts) != 1 || string(body.Message.Parts[0].Data) != packetJSON || sent.Header.Get("A2A-Version") != "1.0" {
		t.Fatal(string(sent.Body))
	}
	// Resuming needs only the saved ID.
	got, err := run(t, p, saved.ids[0], new(store))
	if err != nil || string(got) != answerJSON || a.Count(rudytest.Send) != 2 || a.Count(rudytest.Card) != 1 {
		t.Fatal(string(got), err)
	}
}

// An agent without a card fails the connection test but still accepts work. A
// reply without artifacts is completed by reading the task once.
func TestAgentWithoutCard(t *testing.T) {
	var sent, polled atomic.Int32
	var empty atomic.Bool
	saved := new(store)
	base := handler(t, func(w http.ResponseWriter, r *http.Request) {
		switch r.Method + " " + r.URL.Path {
		case "POST /review/message:send":
			sent.Add(1)
			io.WriteString(w, `{"task":{"id":"t1","status":{"state":"TASK_STATE_COMPLETED"}}}`)
		case "GET /review/tasks/t1":
			if polled.Add(1); len(saved.ids) != 1 {
				t.Error("polled before saving")
			}
			if empty.Load() {
				io.WriteString(w, `{"id":"t1","status":{"state":"TASK_STATE_COMPLETED"}}`)
				return
			}
			io.WriteString(w, `{"id":"t1","status":{"state":"TASK_STATE_COMPLETED"},"artifacts":[{"parts":[{"data":`+answerJSON+`}]}]}`)
		case "GET /.well-known/agent-card.json":
			http.NotFound(w, r)
		default:
			t.Error("unexpected route", r.URL.Path)
			w.WriteHeader(400)
		}
	})
	p := Provider{Mode: "a2a", URL: base + "/review"}
	var problem Problem
	if err := Test(t.Context(), p); !errors.As(err, &problem) || sent.Load() != 0 {
		t.Fatal(err)
	}
	got, err := run(t, p, "", saved)
	if err != nil || string(got) != answerJSON || sent.Load() != 1 || polled.Load() != 1 {
		t.Fatal(string(got), err)
	}
	// A task that never has a result is neither resubmitted nor polled again.
	empty.Store(true)
	*saved = store{}
	if got, err := run(t, p, "", saved); !errors.Is(err, errResult) || got != nil || sent.Load() != 2 || polled.Load() != 2 {
		t.Fatal(string(got), err, sent.Load(), polled.Load())
	}
}

func TestTaskOutcomes(t *testing.T) {
	a := rudytest.NewAgent(t, rudy.A2AHTTPJSON)
	p := bind(t, a.Server, "a2a")
	for state, want := range map[string]error{
		"TASK_STATE_CANCELED": ErrCanceled, "TASK_STATE_REJECTED": ErrRejected, "TASK_STATE_FAILED": nil, "TASK_STATE_INPUT_REQUIRED": nil,
	} {
		a.Reply(rudytest.TaskReply{State: state, Text: "secret"})
		_, err := run(t, p, "", new(store))
		if err == nil || want != nil && !errors.Is(err, want) || want == nil && errors.Is(err, ErrUncertain) || strings.Contains(err.Error(), "secret") {
			t.Error(state, err)
		}
	}
	for _, value := range []string{
		"null", "[]", strings.Replace(answerJSON, `["e1"]`, "null", 1), strings.Replace(answerJSON, `["replay"]`, `[123]`, 1),
		strings.Replace(answerJSON, "check mapping", " 　", 1), strings.Replace(answerJSON, "}", `,"secret":true}`, 1),
	} {
		a.Reply(rudytest.TaskReply{Data: json.RawMessage(value)})
		if raw, err := run(t, p, "", new(store)); !errors.Is(err, errResult) || raw != nil {
			t.Error("unexpected result accepted", value, err)
		}
	}
}

func TestRefuseBeforeSending(t *testing.T) {
	base := handler(t, func(w http.ResponseWriter, r *http.Request) { t.Error("unexpected network call") })
	p := Provider{Mode: "a2a", URL: base}
	for _, value := range []string{"", "null", "[]", strings.Repeat(" ", maxBody) + packetJSON} {
		if _, err := Run(t.Context(), p, "m", json.RawMessage(value), "", nil); err == nil || errors.Is(err, ErrUncertain) {
			t.Fatal("invalid packet must fail before send")
		}
	}
	t.Setenv("TEST_KEY", "")
	for _, mode := range []string{"llm", "a2a", "corgi"} {
		p := Provider{Mode: mode, URL: base, KeyEnv: "TEST_KEY", Model: "demo", Project: "prj_1", Alias: "review"}
		if err := Test(t.Context(), p); err == nil {
			t.Error("missing key")
		}
		if _, err := run(t, p, "", new(store)); err == nil || errors.Is(err, ErrUncertain) {
			t.Error("missing key must fail before send", err)
		}
	}
}

func TestPollingHonorsCallerDeadline(t *testing.T) {
	a := rudytest.NewAgent(t, rudy.A2AHTTPJSON)
	p := bind(t, a.Server, "a2a")
	a.Reply(done(100))
	ctx, cancel := context.WithTimeout(t.Context(), 300*time.Millisecond)
	defer cancel()
	_, err := Run(ctx, p, "m1", json.RawMessage(packetJSON), "", new(store).save)
	if !errors.Is(err, ErrUncertain) || !errors.Is(err, context.DeadlineExceeded) || a.Count(rudytest.Send) != 1 || a.Count(rudytest.Cancel) != 0 {
		t.Fatal("expected uncertain deadline", err)
	}
}

func TestNoReplayOrLeak(t *testing.T) {
	t.Setenv("TEST_KEY", "secret")
	for _, mode := range []string{"llm", "a2a"} {
		for _, kind := range []string{"redirect", "disconnect", "unavailable", "oversize", "save failure", "refused", "cancel"} {
			if mode == "llm" && kind == "save failure" {
				continue
			}
			t.Run(mode+" "+kind, func(t *testing.T) {
				var called atomic.Int32
				ctx, cancel := context.WithCancel(t.Context())
				defer cancel()
				base := handler(t, func(w http.ResponseWriter, r *http.Request) {
					if called.Add(1) != 1 {
						t.Error("unexpected follow-up")
						w.WriteHeader(400)
						return
					}
					io.Copy(io.Discard, r.Body)
					switch kind {
					case "redirect":
						http.Redirect(w, r, "/secret", 307)
					case "disconnect":
						panic(http.ErrAbortHandler)
					case "unavailable":
						http.Error(w, "secret", 503)
					case "oversize":
						// Valid replies apart from their size.
						pad := strings.Repeat(" ", maxBody)
						if mode == "llm" {
							io.WriteString(w, pad+`{"choices":[{"finish_reason":"stop","message":{"content":"{}"}}]}`)
							return
						}
						io.WriteString(w, pad+`{"message":{"role":"ROLE_AGENT","parts":[{"data":`+answerJSON+`}]}}`)
					case "save failure":
						io.WriteString(w, `{"task":{"id":"t1","status":{"state":"TASK_STATE_COMPLETED"},"artifacts":[{"parts":[{"data":`+answerJSON+`}]}]}}`)
					case "refused":
						http.Error(w, "secret", 403)
					case "cancel":
						cancel()
						panic(http.ErrAbortHandler)
					}
				})
				p := Provider{Mode: mode, URL: base, KeyEnv: "TEST_KEY", Model: "demo"}
				save := func(string) error { return errors.New("secret") }
				_, err := Run(ctx, p, "m1", json.RawMessage(packetJSON), "", save)
				if err == nil || errors.Is(err, ErrUncertain) != (kind != "refused") || strings.Contains(err.Error(), "secret") || called.Load() != 1 {
					t.Fatal(err)
				}
				if kind == "cancel" && (!errors.Is(err, context.Canceled) || errors.Is(err, ErrCanceled)) {
					t.Fatal(err)
				}
			})
		}
	}
}

func corgiServer(t *testing.T) (*rudytest.Corgi, Provider) {
	t.Helper()
	c := rudytest.NewCorgi(t)
	c.SetInputContract(json.RawMessage(`{"type":"object","required":["reportId","changes","paths","evidence"]}`))
	return c, bind(t, c.Server, "corgi")
}

func TestCorgi(t *testing.T) {
	c, p := corgiServer(t)
	if err := Test(t.Context(), p); err != nil || c.Count(rudytest.Send) != 0 {
		t.Fatal("probe", err)
	}
	c.Reply(rudytest.CorgiReply{TaskReply: done(1)})
	saved := new(store)
	got, err := run(t, p, "", saved)
	if err != nil || string(got) != answerJSON || !slices.Equal(saved.ids, c.TaskIDs()) {
		t.Fatal(string(got), err)
	}
	// A paused alias refuses new work but still answers for existing tasks.
	c.Pause()
	if got, err := run(t, p, saved.ids[0], new(store)); err != nil || string(got) != answerJSON {
		t.Fatal(string(got), err)
	}
	if _, err := run(t, p, "", new(store)); err == nil || errors.Is(err, ErrUncertain) {
		t.Fatal(err)
	}
	if c.Count(rudytest.Send) != 1 {
		t.Fatal("unexpected submission")
	}
}

func TestCorgiRefusesUntrustedTarget(t *testing.T) {
	contract := func(raw string) func(*rudytest.Corgi, *Provider) {
		return func(c *rudytest.Corgi, _ *Provider) { c.SetInputContract(json.RawMessage(raw)) }
	}
	for name, change := range map[string]func(*rudytest.Corgi, *Provider){
		"tampered card": func(c *rudytest.Corgi, _ *Provider) { c.SetCard(rudytest.CardTampered) },
		"unsigned card": func(c *rudytest.Corgi, _ *Provider) { c.SetCard(rudytest.CardUnsigned) },
		"alias":         func(_ *rudytest.Corgi, p *Provider) { p.Alias = "different" },
		"project":       func(_ *rudytest.Corgi, p *Provider) { p.Project = "slug" },
		"type":          contract(`{"type":"array"}`),
		"required":      contract(`{"type":"object","required":["unrelated"]}`),
		"extra fields":  contract(`{"type":"object","additionalProperties":false}`),
	} {
		c, p := corgiServer(t)
		change(c, &p)
		if _, err := run(t, p, "", new(store)); err == nil || errors.Is(err, ErrUncertain) || c.Count(rudytest.Send) != 0 {
			t.Error(name, err)
		}
	}
}

// Work may go to a target without a contract, but the administrator is told.
func TestCorgiWithoutContract(t *testing.T) {
	c, p := corgiServer(t)
	c.SetInputContract(nil)
	var problem Problem
	if err := Test(t.Context(), p); !errors.As(err, &problem) {
		t.Fatal(err)
	}
	c.Reply(rudytest.CorgiReply{TaskReply: done(0)})
	if _, err := run(t, p, "", new(store)); err != nil {
		t.Fatal(err)
	}
}

func TestCorgiReceipt(t *testing.T) {
	for _, receipt := range []rudytest.ReceiptState{rudytest.ReceiptMissing, rudytest.ReceiptTampered} {
		c, p := corgiServer(t)
		c.Reply(rudytest.CorgiReply{TaskReply: done(0), Receipt: receipt})
		saved := new(store)
		if raw, err := run(t, p, "", saved); !errors.Is(err, ErrReceipt) || raw != nil || len(saved.ids) != 1 {
			t.Fatal(err)
		}
		if _, err := run(t, p, saved.ids[0], new(store)); !errors.Is(err, ErrReceipt) || c.Count(rudytest.Send) != 1 {
			t.Fatal(err)
		}
	}
}

func TestCorgiLostReply(t *testing.T) {
	for name, tc := range map[string]struct {
		fault rudytest.Fault
		found bool
	}{"found": {rudytest.LoseResponse(), true}, "unknown": {rudytest.Disconnect(), false}} {
		t.Run(name, func(t *testing.T) {
			c, p := corgiServer(t)
			c.Fail(rudytest.Send, tc.fault)
			c.Reply(rudytest.CorgiReply{TaskReply: done(1)})
			saved := new(store)
			check := func(got json.RawMessage, err error) {
				t.Helper()
				if tc.found && (err != nil || string(got) != answerJSON || !slices.Equal(saved.ids, c.TaskIDs())) ||
					!tc.found && (!errors.Is(err, ErrUncertain) || len(saved.ids) != 0) {
					t.Fatal(string(got), err, saved.ids)
				}
			}
			check(run(t, p, "", saved))
			// A restart before the task ID was saved.
			saved.ids = nil
			check(Recover(t.Context(), p, "m1", saved.save))
			if c.Count(rudytest.Send) != 1 {
				t.Fatal("resubmitted")
			}
		})
	}
}

func TestRecoverNeedsCorgi(t *testing.T) {
	base := handler(t, func(w http.ResponseWriter, r *http.Request) { t.Error("unexpected network call") })
	for _, mode := range []string{"llm", "a2a"} {
		if _, err := Recover(t.Context(), Provider{Mode: mode, URL: base, Model: "demo"}, "m1", new(store).save); !errors.Is(err, ErrUncertain) {
			t.Fatal(err)
		}
	}
}
