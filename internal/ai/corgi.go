package ai

import (
	"bytes"
	"crypto/ed25519"
	"encoding/base64"
	"encoding/json"
	"errors"
	"net/http"
	"strings"
)

const (
	cardPath    = "/.well-known/agent-card.json"
	recoveryURI = "https://corgi.internal/ext/recovery/v1"
)

// GetAgent accepts a slug. Subsequent requests use the canonical project ID
// from the same Gateway, never an arbitrary URL supplied by discovery.
func (c *client) discover(submitting bool) error {
	const projects = "/v1/projects/"
	alias := "/agents/" + c.p.Alias
	var a struct {
		Alias, Status, CardURL, AgentCardURL, A2AHTTPURL string
		BusinessContractSchema                           json.RawMessage
	}
	if _, err := c.request(projects+c.p.Project+alias, nil, false, &a); err != nil {
		return err
	}
	if a.Alias != c.p.Alias || submitting && a.Status != "available" {
		return errors.New("Corgi 發布目標不可用")
	}
	if a.CardURL == "" {
		a.CardURL = a.AgentCardURL
	}
	root := strings.TrimSuffix(a.CardURL, cardPath)
	if a.CardURL == "" {
		root = strings.TrimSuffix(a.A2AHTTPURL, "/http")
	}
	id := strings.TrimSuffix(strings.TrimPrefix(root, c.base+projects), alias)
	if !segment.MatchString(id) || root != c.base+projects+id+alias ||
		(strings.HasPrefix(c.p.Project, "prj_") && c.p.Project != id) ||
		(a.CardURL != "" && a.CardURL != root+cardPath) ||
		(a.AgentCardURL != "" && a.AgentCardURL != root+cardPath) ||
		(a.A2AHTTPURL != "" && a.A2AHTTPURL != root+"/http") {
		return errors.New("不信任 Corgi 探索回傳的目標")
	}
	if submitting && !acceptsPacket(a.BusinessContractSchema) {
		return errors.New("Corgi 發布的輸入契約與判讀資料不相容")
	}
	c.agentPath = projects + id + alias
	return nil
}

// Preflight the Bloodhound envelope. Gateway enforces nested JSON Schema rules.
func acceptsPacket(raw json.RawMessage) bool {
	var schema struct {
		Type                 string
		Required             []string
		Properties           map[string]struct{ Type string }
		AdditionalProperties json.RawMessage
	}
	if json.Unmarshal(raw, &schema) != nil || schema.Type != "object" {
		return false
	}
	fields := map[string]string{"reportId": "string", "changes": "array", "paths": "array", "evidence": "array",
		"operation": "string", "version": "string", "gaps": "array"}
	for _, name := range schema.Required {
		if fields[name] == "" {
			return false
		}
	}
	for name, want := range fields {
		prop, ok := schema.Properties[name]
		if (!ok && string(schema.AdditionalProperties) == "false") || (prop.Type != "" && prop.Type != want) {
			return false
		}
	}
	return true
}

// On a lost SendMessage response, only a positive lookup under recovery/v1
// identifies a task. A missing or unknown lookup never authorizes another POST.
func (c *client) lookup(messageID string) string {
	var card struct {
		SupportedInterfaces []struct{ URL, ProtocolBinding, ProtocolVersion string }
		Capabilities        struct {
			Extensions []struct {
				URI    string
				Params struct {
					LookupByMessageID bool
					Retention         string
				}
			}
		}
	}
	if !c.signedCard(&card) {
		return ""
	}
	var bound, supported bool
	for _, i := range card.SupportedInterfaces {
		if i.ProtocolBinding == "HTTP+JSON" && i.ProtocolVersion == "1.0" && i.URL == c.base+c.agentPath+"/http/v1" {
			bound = true
		}
	}
	for _, ext := range card.Capabilities.Extensions {
		if ext.URI == recoveryURI && ext.Params.LookupByMessageID && ext.Params.Retention == "taskLifetime" {
			supported = true
		}
	}
	if !bound || !supported {
		return ""
	}
	headers := make(http.Header)
	headers.Set("A2A-Extensions", recoveryURI)
	headers.Set("Corgi-Message-Id", base64.RawURLEncoding.EncodeToString([]byte(messageID)))
	var page struct{ Tasks []task }
	h, err := c.request("/tasks?pageSize=1", nil, true, &page, headers)
	if err != nil || strings.Join(h.Values("Corgi-Lookup"), ",") != "found" || len(page.Tasks) != 1 || !segment.MatchString(page.Tasks[0].ID) {
		return ""
	}
	for _, uri := range strings.Split(strings.Join(h.Values("A2A-Extensions"), ","), ",") {
		if strings.TrimSpace(uri) == recoveryURI {
			return page.Tasks[0].ID
		}
	}
	return ""
}

// Recovery trusts only the Gateway's own Ed25519 card and fixed JWKS endpoint.
// The Gateway emits ASCII field names and no numeric claims. Sorted map keys
// and unescaped HTML give canonical JSON for this card format.
func (c *client) signedCard(out any) bool {
	var card map[string]any
	if _, err := c.request(c.agentPath+cardPath, nil, false, &card); err != nil {
		return false
	}
	sigs, _ := card["signatures"].([]any)
	if len(sigs) != 1 {
		return false
	}
	delete(card, "signatures")
	sig, _ := sigs[0].(map[string]any)
	protected, _ := sig["protected"].(string)
	signature, _ := sig["signature"].(string)
	encoding := base64.RawURLEncoding.Strict()
	header, err := encoding.DecodeString(protected)
	var h struct {
		Alg, Kid  string
		Crit, B64 json.RawMessage
	}
	if err != nil || json.Unmarshal(header, &h) != nil || h.Alg != "EdDSA" || h.Kid == "" || h.Crit != nil || h.B64 != nil {
		return false
	}
	signatureBytes, err := encoding.DecodeString(signature)
	if err != nil || len(signatureBytes) != ed25519.SignatureSize {
		return false
	}
	var payload bytes.Buffer
	enc := json.NewEncoder(&payload)
	enc.SetEscapeHTML(false)
	if enc.Encode(card) != nil {
		return false
	}
	raw := bytes.TrimSpace(payload.Bytes())
	signed := []byte(protected + "." + encoding.EncodeToString(raw))
	var jwks struct {
		Keys []struct{ Kid, Kty, Crv, Alg, Use, X string }
	}
	if _, err := c.request("/v1/.well-known/jwks.json", nil, false, &jwks); err != nil {
		return false
	}
	for _, k := range jwks.Keys {
		if k.Kid != h.Kid || k.Kty != "OKP" || k.Crv != "Ed25519" || k.Alg != "EdDSA" || k.Use != "sig" {
			continue
		}
		pub, err := encoding.DecodeString(k.X)
		return err == nil && len(pub) == ed25519.PublicKeySize && ed25519.Verify(pub, signed, signatureBytes) && json.Unmarshal(raw, out) == nil
	}
	return false
}
