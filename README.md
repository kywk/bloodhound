![Bloodhound traces a change to an amount field downstream and lists affected, pending and excluded paths.](docs/assets/brand/hero.png)

# Bloodhound

Bloodhound starts from a field change in an HTTP API or SAP RFC and traces it hop by hop to the services, APIs and screens it affects. Every finding comes with a version, a reason and its source.

English | [繁體中文](README.zh-TW.md)

## Why Bloodhound

When a field is renamed, changes type or is calculated differently, a call graph only tells you who uses the API. It does not tell you what will break. If an amount changes from excluding tax to including it, the type stays the same, yet a downstream service may charge tax twice.

Bloodhound is for teams that maintain several backend and frontend services and need to assess a field change, and warn the right people, before it ships.

## How it works

```mermaid
flowchart LR
    S["Service indexes and SAP contracts"] --> B["Bloodhound"]
    C["Field change"] --> B
    B --> R["Affected, needs review and excluded paths, with evidence"]
```

- **Impact analysis** follows a field as it is renamed, calculated, displayed and validated. Each path is affected, needs review or excluded. A path without enough evidence needs review. It is never reported as safe.
- **Architecture explorer** shows who calls whom as a graph or a list, and can start a change case from any upstream operation.
- **Versions and access** follow what is actually deployed. Each time a report is opened, Bloodhound checks read access and evidence again.
- **AI review (optional)** uses an LLM, an external A2A agent or Corgi to explain the impact and suggest checks. It never changes a verdict.

Each service builds its index in its own CI. Nuxt/Vue and Spring Java are supported today.

## Quick start

You need Go 1.26 or later. The first run downloads the dependencies. Demo mode uses synthetic data and skips sign-in, so use it only on your own machine.

```sh
git clone https://github.com/kywk/bloodhound.git
cd bloodhound
go run . -demo -data .local/reports
```

The interface opens in Traditional Chinese. To follow these steps in English, open the menu at the top right of the workbench and choose **English**.

1. Open the [workbench](http://127.0.0.1:8765) and select **Run analysis**. You should see 7 paths: 4 affected, 2 that need review and 1 excluded.
2. Open the [architecture explorer](http://127.0.0.1:8765/explore.html), search for `orders` and select `GET /orders/{id}`. You should see 8 nodes and 7 relations.

## Documentation

| Goal | Document |
|---|---|
| Create cases and read reports | [User guide](docs/en/guides/user-guide.md) |
| Deploy to a host | [Deployment guide](docs/en/guides/deployment.md) |
| Index your frontend and backend services | [Service indexes](docs/examples/ci/README.md) |
| Connect an API client or an agent | [HTTP API](docs/en/guides/api.md), [agent tools](docs/en/guides/agents.md) |
| Everything else | [Documentation index](docs/README.md) |

## Status, contributing and license

The project is at an early stage. Features are verified with synthetic data, and each production site must complete its own [site acceptance](docs/en/guides/acceptance.md). Progress is in the [task list](docs/tracking/tasks.md) (Traditional Chinese).

Report problems through [Issues](https://github.com/kywk/bloodhound/issues). Before you change code, read the [development guide](docs/en/guides/development.md). Examples and tests may contain synthetic data only.

Copyright 2026 yu-zhi.chen. Licensed under the [Apache License 2.0](LICENSE). Keep the [NOTICE](NOTICE) file when you redistribute it.
