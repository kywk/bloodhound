# Raggle v3 read-only adapter

English | [繁體中文](README.zh-TW.md)

The Go service calls `knowledge.py` once per query as the verified user. It needs Python 3.12, a Raggle Python client of the same version as the database migrations, and the client's dependencies, including psycopg 3. No SAP connection is needed. The adapter does not import or change knowledge. The Raggle client still writes to its existing access audit on every read.

## Site settings

Set a fixed command in the Go project settings, such as the array below. The site administrator maintains the second file, which must be read-only for the service account. Never accept a command, settings file, DSN, index or source path from an HTTP request.

```json
{"adapter":["/opt/bh/bin/python3","-B","/opt/bh/adapters/knowledge.py","/etc/bh/knowledge.json"]}
```

The next example is the separate `knowledge.json`. Use a registered consumer login role that has `dogstack_app` and is subject to RLS. The administrator sets `DEMO_READER_DSN` in the process environment. Do not put passwords in the file.

```json
{
  "projects": {
    "demo": {
      "project": "demo",
      "workspace": "demo-space",
      "consumer": "bh-demo",
      "purpose": "impact-analysis",
      "dsn_env": "DEMO_READER_DSN",
      "services": ["demo-catalog", "demo-summary", "demo-web"],
      "search_mode": "hybrid",
      "bundle_root": "/srv/demo/bundles",
      "source_users": ["reader"],
      "excerpt_users": []
    }
  }
}
```

- The outer key is the Go project ID. The inner `project` is the Raggle project ID and defaults to the outer key. `purpose` defaults to `impact-analysis`. The Go side verifies sign-in, project and user. Do not let users run this command directly.
- Each stdin holds exactly one JSON object. Services without a chosen version are resolved by `environment` and an RFC3339 time with a time zone. Without a time, the current time is used. Published snapshots that run side by side are all kept, and missing ones are listed as gaps. `versions` can hold an array of full lowercase Git SHAs for a site service, including preview versions the user may read. An empty array cannot be used to mean the latest version.
- With a `query`, operations, features and the operations that own matching fields move to the front, following Raggle's results. Search returns at most 100 results per version. The default `hybrid` mode sends the query text to the vector endpoint configured in Raggle's `RAGGLE_EMBED_*` settings and falls back to text search when vectors are unavailable. If query text must not be sent, set `lexical`. The graph query separately lists up to 5,000 visible entities of each kind per version and reports a gap beyond that.

```json
{"project":"demo","user":"reader","environment":"demo","at":"2026-02-01T08:00:00+08:00","versions":{"demo-summary":["bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"]},"query":"total"}
```

stdout holds only JSON with `operations`, `edges` and `gaps`. When there are gaps, `gapCodes` follows in the same order. If read access cannot be checked or the run fails, the adapter returns an empty catalog and a general gap without the underlying error. On every edge, `upstream` pins the provider version and `version` pins the consumer version. Features keep their v3 IDs and use the `ui` protocol. The Go side merges static contracts and use mappings that are authorized separately.

## Internal method queries

When a request contains `"view":"internals"`, [internals.py](internals.py) reads the internal calls of one operation. `protocol` is `http` or `ui`, and the version must be a full lowercase Git SHA.

```json
{"view":"internals","project":"demo","user":"reader","service":"demo-orders","operation":"demo-orders:GET /orders/{id}","version":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","protocol":"http"}
```

The adapter first checks read access to the operation through Raggle, then checks `source_users`, and only then opens the CodeGraph of the same version. Users in `source_users` therefore get source analysis and can also see class, method and file names with line numbers. Everyone else gets only `restricted`, which does not reveal whether an index exists. If the operation is not readable, the index does not match or no single entry can be confirmed, the answer is `unavailable`. For the response format and traversal limits, see the [design](../docs/en/architecture/architecture-explorer.md#internal-graph-contract).

## CI evidence of the same version

The administrator mounts trusted, immutable [CI artifacts](../docs/examples/ci/README.md). The directory is `<bundle_root>/<service>/<commit>/<run>/`, and one version can have several builds. The adapter looks in this order: the path named in the project's `bundles`, `published.json`, `preview.json`, a manifest directly in the commit directory, and finally the only run that contains a manifest. A named path has the form `"bundles":{"demo-summary":{"full SHA":"/srv/demo/chosen-directory"}}`. If a selection record is wrong or the manifest hash does not match, the adapter reports a gap and does not guess another artifact. If preview and production use different storage roots, configure separate site projects or name the approved preview directory explicitly. Checksums only prove that contents match. The site must make sure the publisher and the mount can be trusted.

1. Check deployment and entity visibility again through Raggle, then query relations with the whole set of versions pinned. Operations and fields come only from visible nodes, and locations only from readable relation evidence. The original snapshot cannot widen access.
2. Compare the identity in `manifest.json`, the SHA-256 of `snapshot.json` and Raggle's `SnapshotRef.content_digest`. If they do not match, keep the Raggle results and turn off the CI additions for that version. CodeGraph must be marked complete and pass the file hash check. SQLite opens with `mode=ro&immutable=1`. A missing index is reported as a gap.
3. `uses` and `call` produce reverse candidates. For Spring calls with several steps, the last outbound location is used. Field relations keep `forward`, `derive` and `validate`. Declared or reviewed `supplies` become `request`. With only inferred, read or deserialize evidence, the use stays `unknown`, and display, strict parsing or exclusion is never assumed. Go locates evidence by consumer version, so the adapter only lists a gap when another snapshot holds the relation evidence.

### Optional evidence.json

The same trusted CI run can store `evidence.json` beside the manifest. `build --include-sources` in the CI example creates this file and the sources it cites, and `--mappings` merges approved mappings at build time. A new `evidence.json` is covered by the manifest checksums, so do not edit it later. Replace the hash fields below with the real SHA-256 values in 64 lowercase hexadecimal characters. Replace the sample `evidence_id` with an evidence ID from a relation in the snapshot.

```json
{
  "service": "demo-summary",
  "commit": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "snapshot_sha256": "SHA-256 of the snapshot.json file",
  "sources": {"src/main/java/Summary.java": "SHA-256 of the source file at this version"},
  "mappings": [{
    "status": "reviewed",
    "evidence_id": "java-call:src/main/java/Summary.java:143",
    "from": "demo-catalog:GET /catalog",
    "to": "demo-summary:GET /summary",
    "direction": "output",
    "field": "amount",
    "use": "derive",
    "target": "gross",
    "group": "Amount conversion"
  }]
}
```

- `mappings` can only add field uses to readable calls. The evidence ID, both operations and the field must match. Only `reviewed` and deterministically `extracted` entries are accepted. Mappings and group names must be safe to show to readers of the call. A mapping cannot name another source location or excerpt. `*` means the whole payload. Supported uses are `forward`, `derive`, `display`, `branch`, `request`, `unknown`, `strict`, `tolerant`, `ignore` and `validate`.
- A `reviewed` mapping can include an `accepts` string array of allowed values or types. Only `strict`, `ignore` and `tolerant` entries whose parsing and use were fully checked may set `complete:true`. Unreviewed mappings never carry these two fields.
- `sources` points to `source/<relative path in the evidence>` in the same directory. Only project source readers in `source_users` get source analysis and [internal method queries](#internal-method-queries). They must also be in `excerpt_users` to receive one-line excerpts of up to 240 characters. Both lists are empty by default. List only users who may read all added sources of the project. Excerpts must also be suitable for the review channel that the report uses.
- For Vue, the adapter recognizes direct `await` bindings in `<script setup>`, template interpolation and simple conditions. For Spring, it checks outbound locations against the method ranges of CodeGraph `nodes` and Raggle symbols. When CodeGraph has no node, it uses Raggle `get` to check for the only readable method range in the same file and version. It recognizes direct returns, simple conditions, single-field renames with `Map.of` and constant arithmetic. Dynamic keys, data flow across methods and unsupported syntax stay candidates until CI provides verifiable mappings.

## Synthetic tests

Run these in a confirmed isolated copy. The working directory, `HOME`, `TMPDIR`, caches, Python environment, Node dependencies and database must all be inside this run's test directory under `~/workspace/`. Set `PYTHONDONTWRITEBYTECODE=1` first so that extractor subprocesses use it too.

```sh
python3 -B -m unittest discover -s adapters -p 'test_*.py' -v
go build -o .local/bloodhound .
BH_TEST_SERVER="$PWD/.local/bloodhound" python3 -B adapters/postgres_smoke.py -v
```

The last command needs a disposable, empty PostgreSQL cluster with Raggle migrations applied and the required extensions enabled. Set `BH_TEST_ADMIN_DSN` to an administrator connection that can import data, create login roles and grant `dogstack_app`. New roles must be able to sign in from the same host. Without it, the test is skipped. Install Raggle from source at the same version. It needs `extractors/`, the installed dependencies of the Nuxt extractor, Node.js 20 or later and the CodeGraph CLI on `PATH`.

The script creates three synthetic services and builds snapshots and indexes with the real Nuxt and Spring extractors and the CI `write_bundle`. It checks deployment queries, field calculation and display, internal methods and pinned versions, then queries again after a user leaves `source_users` and after an audience is removed. With `BH_TEST_SERVER`, it also runs a synthetic SAP contract, two HTTP APIs and a UI feature through the Go service, and checks that reports reopen and that removed access is refused. The test removes its temporary directory. The test host administrator removes the roles and data with the dedicated cluster. Do not run it on a shared cluster.
