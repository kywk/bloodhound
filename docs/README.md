# Documentation index

English | [繁體中文](README.zh-TW.md)

## Choose by task

| What you want to do | Document |
|---|---|
| Try it | [README](../README.md#quick-start) |
| Analyze a change, read a report, explore calls | [User guide](en/guides/user-guide.md) |
| Deploy to a host | [Deployment guide](en/guides/deployment.md) → [site acceptance](en/guides/acceptance.md) |
| Look up settings, environment variables and limits | [Configuration reference](en/guides/configuration.md) |
| Operate, back up, troubleshoot, upgrade | [Operations manual](en/guides/operations.md) |
| Add SAP contracts and SDK mappings | [Contracts and mappings](en/guides/contracts.md) |
| Index frontend and backend services | [Service indexes](examples/ci/README.md), [Raggle adapter](../adapters/README.md) |
| Turn on AI review | [Review channels](en/guides/providers.md) |
| Let agents query Bloodhound | [Agent tools](en/guides/agents.md) |
| Integrate with the API | [HTTP API](en/guides/api.md) |
| Change the code | [Development guide](en/guides/development.md), [project rules](../AGENTS.md) (Traditional Chinese) |
| Package and release | [Packaging and pipeline](../ci/README.md) |

## Specifications and design

| Document | What it covers |
|---|---|
| [Product specification](en/requirements/spec.md) | Required behavior and the synthetic acceptance baseline |
| [Architecture explorer specification](en/requirements/architecture-explorer.md) | Scenarios and acceptance cases for the explorer |
| [Architecture](en/architecture/overview.md) | Components, version selection, verdict and access rules |
| [Architecture explorer design](en/architecture/architecture-explorer.md) | Call graph contract, traversal and drawing rules |
| [Interface design](../DESIGN.md) | Color, layout, interaction and wording (Traditional Chinese) |
| [Glossary](en/GLOSSARY.md) | Definitions of product terms |

## Architecture decisions

The decision records are in Traditional Chinese.

| Number | Decision |
|---|---|
| [0001](adr/0001-go-server.md) | Go takes over the server |
| [0002](adr/0002-versioned-service-indexes.md) | Each service builds its index; analysis spans services |
| [0003](adr/0003-offline-rfc-contracts.md) | Locate SAP RFCs through versioned contracts |
| [0004](adr/0004-evidence-and-ai.md) | Keep path verdicts and AI review separate |
| [0005](adr/0005-ai-integration-boundaries.md) | Service builds and case reviews manage AI separately |
| [0006](adr/0006-deployments-and-index-coverage.md) | Record deployment time and index publication separately |
| [0007](adr/0007-rudy-for-ai-channels.md) | Use Rudy for review channel communication |
| [0008](adr/0008-architecture-explorer.md) | The explorer and impact analysis share data |
| [0009](adr/0009-internal-call-visibility.md) | Only source readers can see internal methods |
| [0010](adr/0010-cache-without-authorization.md) | Cache only data without authorization results |
| [0011](adr/0011-codes-beside-sentences.md) | Put codes beside server sentences for translation |

## Progress and records

The [task list](tracking/tasks.md) shows status, site onboarding and release conditions. The [acceptance records](tracking/devlog/) keep the inputs, commands and measurements of each run. They describe the version at that time and are in Traditional Chinese. For current behavior, use the documents above.
