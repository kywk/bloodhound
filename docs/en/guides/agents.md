# Provide query tools for agents

English | [繁體中文](../../guides/agents.md)

[API](api.md) · [Review channels](providers.md) · [Configuration reference](configuration.md)

Bloodhound provides two read-only MCP endpoints over Streamable HTTP. Each has its own purpose and credentials.

| Endpoint | Purpose | Credential | When it is open |
|---|---|---|---|
| `/mcp/{project}` | External agents look up more evidence while they review a case | `mcpKeyEnv` | Only while that case is under review |
| `/mcp/{project}/explore` | Search operations and call relations directly, without a case | `explorer.keyEnv` | Any time once it is set up |

The site proxy forwards `/mcp/` separately. It keeps the agent's `Authorization`, skips user sign-in and does not add the site proxy secret. The endpoints accept only a loopback `Host`, so the proxy must send `127.0.0.1:8765`. Otherwise they return `Forbidden: invalid Host header`. The [nginx example](../../examples/nginx.conf) already does this.

## External agents look up evidence

Bloodhound first sends the case to the external agent's A2A interface. If `mcpKeyEnv` is set, the packet also contains an `mcpGrant` for the case. The site proxy must forward `/mcp/{project}` separately, keep the agent's Bearer credential and never add the site proxy secret. Each project uses its own agent secret, separate from the outbound A2A key. The deployment side gives the agent the MCP address and secret in advance.

The Streamable HTTP tool `read_impact_evidence` takes `reportId`, `mcpGrant` and an optional `evidenceId`. Without an evidence ID, it returns the authorized evidence of the case. The server accepts only external A2A cases under review, and checks the original user and sources again on every call. After the task completes or fails, or access is removed, nothing can be read. This service does not accept A2A work from outside.

## Agents query call relations

This optional feature lets an agent used in requirement discussions search operations and trace calls directly, without a change case. Add `explorer` to the project. Without it, the endpoint stays closed.

```json
{"explorer": {"keyEnv": "BH_EXPLORER_TOKEN", "user": "analyst"}}
```

1. Choose a user from `readers`. The agent sees the same operations as this user. Use a reader account made for the agent, and give it the smallest audience in Raggle. Anyone who holds the key can see this scope.
2. The service administrator injects a random secret into the variable named by `keyEnv`. It must not share a variable with `proxyKeyEnv`, `mcpKeyEnv`, `destinations` or another project's `explorer`, or the site settings are invalid. Different variables must also hold different secrets.
3. The site proxy forwards `/mcp/{project}/explore` separately, keeps the agent's Bearer credential and never adds the site proxy secret.
4. In the agent's MCP settings, enter the address and secret and use Streamable HTTP.

| Tool | Purpose |
|---|---|
| `search_operations` | Searches operations with `query`. Returns up to 50 results, the total and the `environment` and `at` that were used. |
| `trace_calls` | Takes the `id` and `version` of a search result as `operation` and `version`, and shows callers, callees or both. You can pass the same `environment` and `at`. |

Responses contain only operations, call directions, basis, source locations and gaps, without internal methods, fields or excerpts. The tools are read-only. Every call reads the catalog again, so once the user is removed from `readers` or loses access in Raggle, the next call fails. Remove `explorer` or replace the secret to turn off only the agent. For input and output formats, see the [design](../architecture/architecture-explorer.md#agent-queries-third-batch-optional).

### Confirm that it works

Run this on a host that can reach the site, with your site's URL and key. `total` in the response should be greater than 0.

```sh
curl --silent --show-error https://bloodhound.example.invalid/mcp/demo/explore \
  --header "Authorization: Bearer $BH_EXPLORER_TOKEN" \
  --header 'Content-Type: application/json' \
  --header 'Accept: application/json, text/event-stream' \
  --data '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search_operations","arguments":{"query":"orders"}}}'
```
