# Set up case review channels

English | [繁體中文](../../guides/providers.md)

The Bloodhound server sends the authorized data of one case to the service you choose. [Rudy](../../adr/0007-rudy-for-ai-channels.md) handles communication for all three channels. Bloodhound starts work at external agents through A2A. If an agent needs more evidence, it must get MCP read access separately. Agents that query call relations without a case use [other credentials](agents.md#agents-query-call-relations). If sending fails, the original report and the chosen channel are kept.

This page covers cases on the site. Summaries and keyword proposals made when a frontend or backend service is built [call a model from CI](../../examples/ci/README.md#add-retrieval-data-with-ai), with separate settings and credentials.

## Base URLs and keys

These are three separate `ai.Provider` examples. Keep any deployment prefix in the URL. The trailing slash is optional.

```json
[
  {"mode":"llm","url":"https://models.example.invalid/gw","model":"demo-chat","keyEnv":"BH_MODEL_KEY","timeout":60},
  {"mode":"a2a","url":"https://agent.example.invalid/review/http/v1","keyEnv":"BH_AGENT_KEY","timeout":90},
  {"mode":"corgi","url":"https://gateway.example.invalid/gw","project":"prj_demo","alias":"review","keyEnv":"BH_WORKSPACE_KEY","timeout":120}
]
```

| Mode | What to put in `url`, and the real request | What `ai.Test` covers |
|---|---|---|
| `llm` | The service root URL without `/v1`. The server posts to `/v1/chat/completions` with the given `model` and [JSON object mode](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create). | Reads `/v1/models` without inference. It does not check whether the list contains the model. If the endpoint has no model list, it says so and does not try a run instead. |
| `a2a` | The full base of the [A2A 1.0 HTTP+JSON](https://a2a-protocol.org/v1.0.0/specification/#11-httpjsonrest-protocol-binding) interface. If the interface includes `/v1`, include it. The server appends `/message:send` or `/tasks/{id}` directly. | Reads `/.well-known/agent-card.json` from the same origin and checks that the card lists the configured interface URL and HTTP+JSON 1.0. It sends no case and looks up no task. |
| `corgi` | The Gateway root URL without `/v1`. `project` is the canonical ID. The server first discovers the alias and verifies the card signature, then uses `/v1/projects/{project}/agents/{alias}/http/v1` on the same Gateway. | Checks the alias, publication state, card signature and destination, and confirms that an input contract is set. Sending a case also needs permission to invoke. |

The connection test does not decide whether you can save the settings. Sending, lookup and resuming never read an external agent's card, so an agent without a card fails the test but can still be saved and used. Confirm it with a synthetic case instead.

The site must first approve the full destination URL together with its `keyEnv`. This field holds only the name of a server environment variable. The server reads the value and sends it as a Bearer token. It can be left out for direct models or external agents that need no authentication. Corgi needs a Workspace API key that may access the project and alias and has `discover` and `invoke`. `project` must be the canonical ID. A slug is refused before anything is sent.

Use HTTPS. Only an explicit `localhost` or loopback IP can use HTTP, for isolated tests. Private IPs are blocked by default. After the site has checked an internal HTTPS URL and key, the deployment side adds `"private":true` to the matching `destinations` item in the [site settings](configuration.md). The admin page cannot change this. The approved ranges are RFC 1918 and `fc00::/7`, without loopback. The resolved IP is checked again when connecting, and special addresses such as `100.64.0.0/10`, metadata services and test networks are always refused. Host names must not contain underscores. User names and passwords, query strings, fragments, escaped paths in the URL and redirects are not allowed. The client connects directly and ignores proxy settings in the environment.

## Requests and replies

The caller first saves the case, versions, original identity, chosen settings and a unique `messageID`, then calls `ai.Run(ctx, p, messageID, packet, "", saveTask)`. This is a synthetic `packet`. Sentences written by the server are in Chinese.

```json
{
  "reportId": "report-1",
  "changes": [{"field":"amount","before":"dollars","after":"cents"}],
  "operation": "orders:GET /orders/{id}", "version": "2.1.0", "gaps": [],
  "paths": [{"status":"affected","changes":[0],"reason":"顯示金額","hops":[
    {"service":"orders","operation":"GET /orders/{id}","version":"2.1.0","field":"amount","use":"上游變更"},
    {"service":"portal","operation":"Details","version":"3.0.0","field":"amount","use":"畫面顯示","evidenceId":"e1"}
  ]}],
  "evidence": [{"id":"e1","service":"portal","version":"3.0.0","file":"Order.vue","line":7,"excerpt":"{{ order.amount }}"}]
}
```

A direct model gets the whole JSON in the user message. For both kinds of agent, Bloodhound sends a POST with `A2A-Version: 1.0` and `Content-Type: application/a2a+json`. The message uses `ROLE_USER`, the original `messageId` and a single `parts[0].data` that holds the object above. When [MCP evidence lookup](agents.md#external-agents-look-up-evidence) is on for an external agent, `mcpGrant` is added. Make sure the agent accepts this contract and produces the format below.

```json
{
  "explanation": "If the display still treats the value as dollars, the amount appears one hundred times larger.",
  "evidenceIds": ["e1"],
  "verification": ["Replay with 125 cents and confirm that the screen shows 1.25 dollars."]
}
```

Corgi accepts new cases only with `status=available`. When you publish the agent, set the `type` of `businessContractSchema` to `object`, such as `{"type":"object","required":["reportId","changes","paths","evidence"]}`. The server validates the packet against the full JSON Schema before sending and does not send it if it does not match. A target without a contract can still receive cases, but the connection test fails. The card must be verified with the Gateway's public key and must declare execution receipts.

For a direct model, the JSON is taken from `choices[0].message.content`, and `finish_reason` must be `stop`. An agent can return a message with `message.role=ROLE_AGENT` or return a `task`. The result is a single `data` object or a text that is pure JSON. An external agent can add text beside `data`, and only the single JSON object is used. A Corgi result can only be a single `data` with a valid execution receipt. The server does not download external attachments and checks fields and types locally. After the caller gets the original JSON, it must still check each citation against the original report, versions and current read access.

## Timeouts, restarts and lookups

- `timeout` is in seconds, 60 by default and 3600 at most. Discovery, sending and polling share the limit, and the parent context also applies. The packet and each HTTP response body after decompression are limited to 2 MiB each.
- When a `task.id` arrives, `saveTask(id)` is called synchronously first, even if the task is already complete. After a restart, pass the same ID as `existingTask` and keep the original identity and channel. This only looks up the task, so the packet can be left out. A known task is never posted again.
- Temporary errors during discovery, lookup and fetching the public key are retried up to two more times. Inference and sending happen only once.
- `errors.Is(err, ai.ErrCanceled)` means that the other side reported a cancellation. Canceling the local context only stops the wait. Polling stops when the task is rejected, fails or needs more input or authorization.
- If the reply to sending is lost and time remains, Corgi looks up the original message identifier at the original Gateway, saves the ID and keeps waiting. After a restart with only the `running` state and no task ID, `ai.Recover` does the same lookup. If nothing is found, the result stays unconfirmed. Models and external agents cannot do this.
- `errors.Is(err, ai.ErrReceipt)` means that the Corgi task completed but its execution receipt is missing, invalid or cannot be verified. The report becomes `invalid`, the result is not used, and nothing is sent again.
- `errors.Is(err, ai.ErrUncertain)` means that acceptance or the result is still unconfirmed. Keep the original identifier. A known task can still be looked up, and without an ID it waits for reconciliation. Do not send again, use a new key or switch services.
- A redirect after sending, a model reply without `finish_reason`, a response that is too large or a format that cannot be recognized all count as unclear results, and the report becomes `uncertain`.

## How to verify

`ai.Validate(p)` checks only the settings. After `ai.Test(ctx, p)` verifies the connection, use a synthetic case to confirm real calls and citations. Do not record keys, original packets, response bodies or task content.

Unit tests simulate the three sources with Rudy's `rudytest`, and failure cases use the standard library `httptest`. They contain only synthetic data. First confirm that the isolated copy, Go cache and temporary directory are under `~/workspace/`, then run `go test ./internal/ai` from the root of the copy. The cases cover sending on all three channels, connection tests without inference, card and receipt verification, lookup after a restart, lost replies, cancellation, address limits and response limits.
