package ai

import (
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strings"
	"sync/atomic"
	"testing"
)

const (
	getAgent = "/gw/v1/projects/demo/agents/review"
	target   = "/gw/v1/projects/prj_1/agents/review"
	endpoint = target + "/http/v1"
)

func corgiProvider(t *testing.T, handler http.HandlerFunc) Provider {
	t.Helper()
	t.Setenv("TEST_TOKEN", "workspace-test")
	base := server(t, func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer workspace-test" {
			t.Error("missing workspace token")
		}
		if strings.HasPrefix(r.URL.Path, endpoint) && r.Header.Get("A2A-Version") != "1.0" {
			t.Error("missing version")
		}
		handler(w, r)
	})
	return Provider{Mode: "corgi", URL: base + "/gw", KeyEnv: "TEST_TOKEN", Project: "demo", Alias: "review", Timeout: 5}
}

func discovery(r *http.Request) string {
	root := "http://" + r.Host + target
	return fmt.Sprintf(`{"alias":"review","status":"available","cardUrl":"%s/.well-known/agent-card.json","a2aHttpUrl":"%s/http","businessContractSchema":{"type":"object","required":["reportId","changes","paths","evidence"]}}`, root, root)
}

func TestCorgiDiscoveryAndTask(t *testing.T) {
	var discoveries, posts atomic.Int32
	p := corgiProvider(t, func(w http.ResponseWriter, r *http.Request) {
		switch r.Method + " " + r.URL.Path {
		case "GET " + getAgent:
			discoveries.Add(1)
			io.WriteString(w, discovery(r))
		case "POST " + endpoint + "/message:send":
			posts.Add(1)
			checkSend(t, r)
			io.WriteString(w, `{"task":`+completed+`}`)
		case "GET " + endpoint + "/tasks/t1":
			io.WriteString(w, completed)
		default:
			t.Error("unexpected Gateway route")
			w.WriteHeader(404)
		}
	})
	if err := Test(t.Context(), p); err != nil || posts.Load() != 0 {
		t.Fatal("probe", err)
	}
	var saved []string
	save := func(id string) error { saved = append(saved, id); return nil }
	for _, id := range []string{"", "t1"} {
		got, err := Run(t.Context(), p, "m1", json.RawMessage(packetJSON), id, save)
		if err != nil || string(got) != answerJSON {
			t.Fatal(string(got), err)
		}
	}
	if discoveries.Load() != 3 || posts.Load() != 1 || len(saved) != 1 || saved[0] != "t1" {
		t.Fatal("expected discovery for each call and one persisted submission")
	}
}

func TestCorgiRejectsUntrustedDiscovery(t *testing.T) {
	for _, tc := range []struct{ from, to string }{
		{"available", "paused"},
		{`"alias":"review"`, `"alias":"different"`},
		{"http://", "https://elsewhere.example/"},
		{"/gw/", "/another/"},
		{"/review/http", "/review/http/../other"},
		{"prj_1", ".."},
		{"object", "array"},
		{"reportId", "unrelated"},
		{`"required"`, `"additionalProperties":false,"required"`},
	} {
		p := corgiProvider(t, func(w http.ResponseWriter, r *http.Request) {
			if r.Method != "GET" || r.URL.Path != getAgent {
				t.Error("unexpected invocation")
			}
			io.WriteString(w, strings.ReplaceAll(discovery(r), tc.from, tc.to))
		})
		if _, err := Run(t.Context(), p, "m1", json.RawMessage(packetJSON), "", nil); err == nil || errors.Is(err, ErrUncertain) {
			t.Errorf("bad discovery accepted or sent for %q", tc.to)
		}
	}
}

func TestCorgiLostReply(t *testing.T) {
	pub, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	encode := base64.RawURLEncoding.EncodeToString
	protected := encode([]byte(`{"alg":"EdDSA","kid":"test"}`))
	for _, lookup := range []string{"found", "unknown", "no echo", "bad signature"} {
		t.Run(lookup, func(t *testing.T) {
			var posts, lookups, saved atomic.Int32
			p := corgiProvider(t, func(w http.ResponseWriter, r *http.Request) {
				switch r.Method + " " + r.URL.RequestURI() {
				case "GET " + getAgent:
					io.WriteString(w, discovery(r))
				case "POST " + endpoint + "/message:send":
					posts.Add(1)
					panic(http.ErrAbortHandler)
				case "GET " + target + cardPath:
					card := fmt.Sprintf(`{"capabilities":{"extensions":[{"params":{"lookupByMessageId":true,"retention":"taskLifetime"},"uri":"%s"}]},"supportedInterfaces":[{"protocolBinding":"HTTP+JSON","protocolVersion":"1.0","url":"http://%s%s"}]}`, recoveryURI, r.Host, endpoint)
					sig := ed25519.Sign(priv, []byte(protected+"."+encode([]byte(card))))
					if lookup == "bad signature" {
						sig[0] ^= 1
					}
					fmt.Fprintf(w, `%s,"signatures":[{"protected":"%s","signature":"%s"}]}`, strings.TrimSuffix(card, "}"), protected, encode(sig))
				case "GET /gw/v1/.well-known/jwks.json":
					fmt.Fprintf(w, `{"keys":[{"kid":"test","kty":"OKP","crv":"Ed25519","use":"sig","alg":"EdDSA","x":"%s"}]}`, encode(pub))
				case "GET " + endpoint + "/tasks?pageSize=1":
					lookups.Add(1)
					if r.Header.Get("Corgi-Message-Id") != "bTE" || r.Header.Get("A2A-Extensions") != recoveryURI {
						t.Error("wrong recovery headers")
					}
					if lookup != "no echo" {
						w.Header().Set("A2A-Extensions", recoveryURI)
					}
					if lookup == "unknown" {
						w.Header().Set("Corgi-Lookup", "unknown")
						io.WriteString(w, `{"tasks":[]}`)
						return
					}
					w.Header().Set("Corgi-Lookup", "found")
					io.WriteString(w, `{"tasks":[{"id":"t1","status":{"state":"TASK_STATE_COMPLETED"}}]}`)
				case "GET " + endpoint + "/tasks/t1":
					if saved.Load() != 1 {
						t.Error("queried before saving recovered ID")
					}
					io.WriteString(w, completed)
				default:
					t.Error("unexpected recovery request")
					w.WriteHeader(404)
				}
			})
			save := func(id string) error {
				if id != "t1" {
					t.Error("wrong recovered ID")
				}
				saved.Add(1)
				return nil
			}
			got, err := Run(t.Context(), p, "m1", json.RawMessage(packetJSON), "", save)
			wantLookups := int32(1)
			if lookup == "bad signature" {
				wantLookups = 0
			}
			if posts.Load() != 1 || lookups.Load() != wantLookups {
				t.Fatal("unexpected send or lookup count")
			}
			if lookup == "found" {
				if err != nil || string(got) != answerJSON || saved.Load() != 1 {
					t.Fatal(err)
				}
			} else if !errors.Is(err, ErrUncertain) || saved.Load() != 0 {
				t.Fatal(err)
			}
		})
	}
}
