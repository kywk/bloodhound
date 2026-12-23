package ai

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

const (
	packetJSON = `{"reportId":"report-1","changes":[],"paths":[],"evidence":[{"id":"e1"}]}`
	answerJSON = `{"explanation":"check mapping","evidenceIds":["e1"],"verification":["replay"]}`
	completed  = `{"id":"t1","status":{"state":"TASK_STATE_COMPLETED"},"artifacts":[{"parts":[{"data":` + answerJSON + `}]}]}`
)

func server(t *testing.T, handler http.HandlerFunc) string {
	t.Helper()
	s := httptest.NewServer(handler)
	t.Cleanup(s.Close)
	return s.URL
}

func TestValidate(t *testing.T) {
	for _, address := range []string{
		"ftp://agent.example", "http://agent.example", "https://token@agent.example",
		"https://agent.example/?key=test", "https://agent.example/#x", "https://agent.example/../go",
		"https://agent.example/%2f", "https://agent.example:65536", "https://0.0.0.0",
		"https://169.254.169.254", "https://[fe80::1]", "http://10.1.0.1",
	} {
		if Validate(Provider{Mode: "a2a", URL: address, AllowPrivate: true}) == nil {
			t.Errorf("accepted %s", address)
		}
	}
	for _, address := range []string{"https://10.1.0.1", "https://[fd00::2]", "https://[::ffff:192.168.1.2]"} {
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
	if allowedIP(netip.MustParseAddr("127.0.0.1"), false, true) || allowedIP(netip.MustParseAddr("10.0.0.2"), false, false) {
		t.Fatal("unsafe DNS result allowed")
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
}

func TestChatAndProbe(t *testing.T) {
	t.Setenv("TEST_KEY", "test-only")
	var calls atomic.Int32
	base := server(t, func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Model    string
			Messages []struct{ Role, Content string }
		}
		if r.Method != "POST" || r.URL.Path != "/gateway/v1/chat/completions" ||
			r.Header.Get("Authorization") != "Bearer test-only" || r.Header.Get("Content-Type") != "application/json" ||
			json.NewDecoder(r.Body).Decode(&body) != nil || body.Model != "demo" || len(body.Messages) != 2 {
			t.Error("unexpected chat request")
			w.WriteHeader(400)
			return
		}
		input := body.Messages[1]
		if input.Role != "user" || (calls.Add(1) == 1) != (input.Content == "{}") || (input.Content != "{}" && input.Content != packetJSON) {
			t.Error("chat probe or packet differs")
		}
		fmt.Fprintf(w, `{"choices":[{"message":{"content":%q},"finish_reason":"stop"}]}`, answerJSON)
	})
	p := Provider{Mode: "llm", URL: base + "/gateway/", Model: "demo", KeyEnv: "TEST_KEY"}
	if err := Test(t.Context(), p); err != nil {
		t.Fatal(err)
	}
	got, err := Run(t.Context(), p, "m", json.RawMessage(packetJSON), "", nil)
	if err != nil || string(got) != answerJSON || calls.Load() != 2 {
		t.Fatal(string(got), err)
	}
}

func TestAgentProbeAndImmediateReply(t *testing.T) {
	base := server(t, func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("A2A-Version") != "1.0" || r.Header.Get("Authorization") != "" {
			t.Error("wrong headers")
		}
		switch r.Method + " " + r.URL.RequestURI() {
		case "GET /agent/v1/tasks?pageSize=1":
			io.WriteString(w, `{"tasks":[]}`)
		case "POST /agent/v1/message:send":
			checkSend(t, r)
			fmt.Fprintf(w, `{"message":{"role":"ROLE_AGENT","parts":[{"text":%q}]}}`, answerJSON)
		default:
			t.Error("wrong A2A route")
			w.WriteHeader(404)
		}
	})
	p := Provider{Mode: "a2a", URL: base + "/agent/v1"}
	if err := Test(t.Context(), p); err != nil {
		t.Fatal(err)
	}
	got, err := Run(t.Context(), p, "m1", json.RawMessage(packetJSON), "", nil)
	if err != nil || string(got) != answerJSON {
		t.Fatal(string(got), err)
	}
}

func checkSend(t *testing.T, r *http.Request) {
	t.Helper()
	var body struct {
		Message struct {
			MessageID, Role string
			Parts           []part
		}
		Configuration struct{ ReturnImmediately bool }
	}
	if r.Header.Get("Content-Type") != "application/a2a+json" || r.Header.Get("A2A-Version") != "1.0" ||
		json.NewDecoder(r.Body).Decode(&body) != nil || body.Message.MessageID != "m1" || body.Message.Role != "ROLE_USER" ||
		len(body.Message.Parts) != 1 || string(body.Message.Parts[0].Data) != packetJSON || !body.Configuration.ReturnImmediately {
		t.Error("invalid A2A SendMessage")
	}
}

func TestSaveBeforePollingAndResume(t *testing.T) {
	var sent, saved, polled atomic.Int32
	base := server(t, func(w http.ResponseWriter, r *http.Request) {
		switch r.Method + " " + r.URL.Path {
		case "POST /message:send":
			sent.Add(1)
			io.WriteString(w, `{"task":{"id":"t1","status":{"state":"TASK_STATE_SUBMITTED"}}}`)
		case "GET /tasks/t1":
			if saved.Load() != 1 {
				t.Error("polled before saving")
			}
			if polled.Add(1) == 1 {
				io.WriteString(w, `{"id":"t1","status":{"state":"TASK_STATE_WORKING"}}`)
				return
			}
			io.WriteString(w, completed)
		default:
			t.Error("unexpected route")
			w.WriteHeader(400)
		}
	})
	p := Provider{Mode: "a2a", URL: base, Timeout: 5}
	save := func(id string) error {
		if id != "t1" {
			t.Error("wrong task id")
		}
		saved.Add(1)
		return nil
	}
	for _, id := range []string{"", "t1"} {
		got, err := Run(t.Context(), p, "m1", json.RawMessage(packetJSON), id, save)
		if err != nil || string(got) != answerJSON {
			t.Fatal(string(got), err)
		}
	}
	if sent.Load() != 1 || saved.Load() != 1 || polled.Load() != 3 {
		t.Fatal("unexpected task lifecycle")
	}
}

func TestTaskFailures(t *testing.T) {
	for _, tc := range []struct {
		name, reply string
		want        error
	}{
		{"canceled", `{"id":"t1","status":{"state":"TASK_STATE_CANCELED"}}`, ErrCanceled},
		{"wrong id", `{"id":"t2","status":{"state":"TASK_STATE_CANCELED"}}`, ErrUncertain},
		{"rejected", `{"id":"t1","status":{"state":"TASK_STATE_REJECTED","message":"secret"}}`, nil},
		{"failed", `{"id":"t1","status":{"state":"TASK_STATE_FAILED"}}`, nil},
		{"interaction", `{"id":"t1","status":{"state":"TASK_STATE_INPUT_REQUIRED"}}`, nil},
		{"missing result", `{"id":"t1","status":{"state":"TASK_STATE_COMPLETED"}}`, errResult},
	} {
		t.Run(tc.name, func(t *testing.T) {
			base := server(t, func(w http.ResponseWriter, r *http.Request) {
				if r.Method != "GET" {
					t.Error("must only poll")
				}
				io.WriteString(w, tc.reply)
			})
			_, err := Run(t.Context(), Provider{Mode: "a2a", URL: base}, "", nil, "t1", nil)
			if err == nil || tc.want != nil && !errors.Is(err, tc.want) || strings.Contains(err.Error(), "secret") {
				t.Fatal(err)
			}
		})
	}
}

func TestInvalidResult(t *testing.T) {
	for _, value := range []string{
		"null", "[]", answerJSON + answerJSON,
		strings.Replace(answerJSON, `["e1"]`, "null", 1),
		strings.Replace(answerJSON, `["replay"]`, `[123]`, 1),
		strings.Replace(answerJSON, "check mapping", " ", 1),
		strings.Replace(answerJSON, "}", `,"secret":true}`, 1),
	} {
		if raw, err := result(json.RawMessage(value)); err == nil || raw != nil {
			t.Error("unexpected result accepted")
		}
	}
}

func TestRefuseBeforeSending(t *testing.T) {
	base := server(t, func(w http.ResponseWriter, r *http.Request) {
		t.Error("unexpected network call")
		w.WriteHeader(400)
	})
	p := Provider{Mode: "a2a", URL: base}
	for _, value := range []string{"", "null", "[]", strings.Repeat(" ", maxBody) + packetJSON} {
		if _, err := Run(t.Context(), p, "m", json.RawMessage(value), "", nil); err == nil || errors.Is(err, ErrUncertain) {
			t.Fatal("invalid packet must fail before send")
		}
	}
	t.Setenv("TEST_KEY", "")
	p.KeyEnv = "TEST_KEY"
	if err := Test(t.Context(), p); err == nil {
		t.Fatal("missing key")
	}
}

func TestPollingHonorsCallerDeadline(t *testing.T) {
	ctx, cancel := context.WithTimeout(t.Context(), 100*time.Millisecond)
	defer cancel()
	base := server(t, func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "GET" {
			t.Error("must not submit")
		}
		io.WriteString(w, `{"id":"t1","status":{"state":"TASK_STATE_WORKING"}}`)
	})
	_, err := Run(ctx, Provider{Mode: "a2a", URL: base, Timeout: 3}, "", nil, "t1", nil)
	if !errors.Is(err, ErrUncertain) || !errors.Is(err, context.DeadlineExceeded) {
		t.Fatal("expected uncertain deadline", err)
	}
}

func TestNoReplayOrLeak(t *testing.T) {
	t.Setenv("TEST_KEY", "secret")
	for _, kind := range []string{"redirect", "disconnect", "unavailable", "oversize", "save failure", "refused", "cancel"} {
		t.Run(kind, func(t *testing.T) {
			var called atomic.Int32
			ctx, cancel := context.WithCancel(t.Context())
			defer cancel()
			base := server(t, func(w http.ResponseWriter, r *http.Request) {
				if called.Add(1) != 1 {
					t.Error("unexpected follow-up")
					w.WriteHeader(400)
					return
				}
				switch kind {
				case "redirect":
					http.Redirect(w, r, "/secret", 307)
				case "disconnect":
					panic(http.ErrAbortHandler)
				case "unavailable":
					http.Error(w, "secret", 503)
				case "oversize":
					io.WriteString(w, strings.Repeat(" ", maxBody)+`{}`)
				case "save failure":
					io.WriteString(w, `{"task":`+completed+`}`)
				case "refused":
					http.Error(w, "secret", 403)
				case "cancel":
					cancel()
					panic(http.ErrAbortHandler)
				}
			})
			p := Provider{Mode: "a2a", URL: base, KeyEnv: "TEST_KEY"}
			save := func(string) error { return errors.New("secret") }
			_, err := Run(ctx, p, "m1", json.RawMessage(packetJSON), "", save)
			wantUncertain := kind != "redirect" && kind != "refused"
			if err == nil || errors.Is(err, ErrUncertain) != wantUncertain || strings.Contains(err.Error(), "secret") || called.Load() != 1 {
				t.Fatal(err)
			}
			if kind == "cancel" && (!errors.Is(err, context.Canceled) || errors.Is(err, ErrCanceled)) {
				t.Fatal(err)
			}
		})
	}
}
