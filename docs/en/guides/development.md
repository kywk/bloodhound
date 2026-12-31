# Development guide

English | [繁體中文](../../guides/development.md)

[Project rules](../../../AGENTS.md) (Traditional Chinese) · [Architecture](../architecture/overview.md) · [Specification](../requirements/spec.md) · [Interface design](../../../DESIGN.md) (Traditional Chinese)

## Prepare the environment

For the tools you need, see the [technology choices](../../../.agent-rules/tech-stack.md) (Traditional Chinese). Build and test in an isolated copy under `~/workspace/`, so that nothing is written back to the source directory.

1. Create the copy. In its root, set private caches and start demo mode.

   ```sh
   umask 077
   mkdir -p .local/tmp .local/cache .local/deps
   export TMPDIR="$PWD/.local/tmp" GOCACHE="$PWD/.local/cache" GOPATH="$PWD/.local/deps"
   export XDG_CACHE_HOME="$PWD/.local/cache" PLAYWRIGHT_BROWSERS_PATH="$PWD/.local/browsers"
   go run . -demo -data "$PWD/.local/reports"
   ```

2. Browser tests also need Playwright. The browser is stored in `PLAYWRIGHT_BROWSERS_PATH`.

   ```sh
   python3 -m venv .local/venv
   .local/venv/bin/pip install playwright
   .local/venv/bin/playwright install chromium
   ```

3. Run `sh ci/check.sh`. Make sure everything passes before you change anything.

Web files are compiled into the executable. After you change `web/`, run `go run` or `go build` again.

## Find the place to change

| To change | Start here |
|---|---|
| Verdicts or reasons | `internal/impact/decision.go`. For the rules, see [verdict precedence](../architecture/overview.md#verdict-precedence) |
| Traversal, stopping conditions and statistics | `internal/impact/analyze.go` |
| Version selection and data gaps | `internal/site/catalog.go` |
| API and access | `internal/site/server.go`, `internal/site/config.go` |
| Compression, caching and web resources | `internal/site/transfer.go`, `internal/site/source.go` |
| Sending to AI, restart and lookup | `internal/site/jobs.go`, `internal/ai/` |
| Workbench | `web/app.js`. For the modules, see [web modules](../architecture/overview.md#web-modules) |
| Architecture explorer | Read the [handoff notes](../../tracking/handoff/architecture-explorer.md) (Traditional Chinese) first |
| Extracting relations from code | `adapters/` and [service indexes](../../examples/ci/README.md) |

If you change several components at once, check the [linked files and hidden constraints](../../../.agent-rules/project-structure.md) (Traditional Chinese).

## Make a change

1. Write a failing test first. To change a verdict, add a minimal case to `internal/impact/rules_test.go` or `analyze_test.go`.
2. Change the code, then replay the [acceptance commands](../../../.agent-rules/verification.md) (Traditional Chinese) for the areas you touched.
3. If you change report content or verdicts, create a report with the version before the change and reopen it with the new version. Old reports must still open with the same content. If that is not possible, update the specification first and explain the effect.
4. Update the specification, design or guides, and leave a record as described in the [tracking rules](../../../.agent-rules/tracking.md) (Traditional Chinese).
5. Run `git diff --cached --name-status` and confirm that there is no private data.

## Write documentation

READMEs are in English with a `README.zh-TW.md` beside them. `docs/en/` holds the English versions of the Chinese documents under the same paths and file names. When you change one, update the other at the same time and keep the same number of headings, table rows and code blocks. ADRs, tracking records, `AGENTS.md` and `DESIGN.md` are in Chinese only.

State each fact in one place and link to it from other documents. The [documentation index](../../README.md) says what each document covers. `python3 -B ci/check_docs.py` checks links, heading anchors, code block syntax and whether English and Chinese documents are paired. Label code blocks `sh`, `json`, `yaml`, `js`, `ts`, `mermaid` or `text`.
