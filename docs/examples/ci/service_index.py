"""Reference CI jobs for a single service. Run from a trusted tools checkout."""

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile


def require(ok, message):
    if not ok:
        raise ValueError(message)


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run_json(command, **kwargs):
    output = subprocess.run(command, check=True, stdout=subprocess.PIPE, **kwargs).stdout
    return json.loads(output)


def checkout(root, commit, dest):
    # Both extractors see the same Git tree, without local files or old indexes.
    git = ["git", "-C", root]
    head = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    require(head == commit, "checkout HEAD differs from the requested commit")
    repo = subprocess.check_output([*git, "rev-parse", "--show-toplevel"], text=True).strip()
    prefix = subprocess.check_output([*git, "rev-parse", "--show-prefix"], text=True).strip()
    tree = commit + ":" + prefix.rstrip("/") if prefix else commit
    with tempfile.TemporaryFile() as archive:
        subprocess.run(["git", "-C", repo, "archive", "--format=tar", tree], stdout=archive, check=True)
        archive.seek(0)
        with tarfile.open(fileobj=archive) as files:
            for member in files:
                require(member.isdir() or member.isfile(), "use a source tree without links")
                require(Path(member.name).parts[0] not in {".codegraph", ".local", "local"},
                        "private files or existing indexes in Git tree")
                files.extract(member, dest, filter="data")


def codegraph(root, output):
    env = dict(os.environ, CODEGRAPH_NO_DAEMON="1", CODEGRAPH_NO_DOWNLOAD="1",
               CODEGRAPH_TELEMETRY="0")
    subprocess.run(["codegraph", "init", "--yes", "--local-only"], cwd=root,
                   env=env, check=True, stdout=subprocess.DEVNULL)
    status = run_json(["codegraph", "status", "--json"], cwd=root, env=env)
    require(status["index"]["state"] == "complete" and status["fileCount"] > 0,
            "CodeGraph did not finish indexing source files")
    source = root / ".codegraph" / "codegraph.db"
    # SQLite backup also includes any committed pages still in the WAL.
    with (closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src,
          closing(sqlite3.connect(output)) as db):
        src.backup(db)
        db.execute("PRAGMA journal_mode=DELETE")
        require(db.execute("PRAGMA quick_check").fetchall() == [("ok",)], "invalid CodeGraph DB")
    keys = ("version", "fileCount", "nodeCount", "edgeCount", "unparsedLanguages")
    return {**{k: status[k] for k in keys}, "index": status["index"]}


def verify(snapshot, args):
    require(snapshot["schema_version"] == 3 and snapshot["commit"] == args.commit
            and snapshot["service"] == args.service and snapshot["repo"] == args.repo
            and snapshot["extractor"]["name"] == "dogstack-" + args.framework,
            "unexpected snapshot version, service, repo, commit or extractor")


def include_sources(snapshot, root, output):
    sources = {}
    for proof in snapshot["evidence"]:
        name = proof.get("file")
        if not name or Path(name).suffix not in {".vue", ".ts", ".js", ".java"}:
            continue
        path = root / name
        require(not Path(name).is_absolute() and path.resolve() == path and path.is_relative_to(root)
                and ".." not in path.parts and path.is_file(), "invalid evidence path")
        if name not in sources:
            dest = output / "source" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
            sources[name] = digest(dest)
    return sources


def graph_manifest(root, output):
    database = output / "codegraph.db"
    try:
        stats = codegraph(root, database)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, sqlite3.Error) as error:
        database.unlink(missing_ok=True)
        print(f"CodeGraph unavailable: {error}", file=sys.stderr)
        return {"index": {"state": "unavailable"}}, {}
    return stats, {"codegraph.db": digest(database)}


def content_digest(snapshot):
    data = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return "sha256:" + hashlib.sha256(data.encode("utf-8")).hexdigest()


def incident_index(snapshot, root):
    # Local modules come from the trusted tools checkout, never the indexed tree.
    from dogstack.snapshot import validate_snapshot
    import incident_java
    import incident_links

    records = []
    if snapshot["extractor"]["name"] == "dogstack-spring":
        records.extend(incident_java.enrich(snapshot, root))
    records.extend(incident_links.enrich(snapshot, root))
    validate_snapshot(snapshot)
    check_records(snapshot, records)
    return records


def check_records(snapshot, records):
    refs = {item["id"] for item in snapshot["evidence"]}
    require(isinstance(records, list) and all(
        item["evidence_id"] in refs and item["kind"] and item["basis"]
        for item in records), "unbound incident evidence")


def write_bundle(snapshot, root, output, *, run, with_sources=False, mappings=None, incidents=False):
    records = incident_index(snapshot, root) if incidents else []
    dump(output / "snapshot.json", snapshot)
    snapshot_sha = digest(output / "snapshot.json")
    stats, hashes = graph_manifest(root, output)
    if with_sources or mappings or incidents:
        extra = {"service": snapshot["service"], "commit": snapshot["commit"],
                 "snapshot_sha256": snapshot_sha,
                 "sources": include_sources(snapshot, root, output) if with_sources else {}}
        if incidents:
            extra["incident"] = records
        if mappings:
            reviewed = json.loads(mappings.read_bytes())
            require(all(reviewed[k] == snapshot[k] for k in ("service", "commit")),
                    "mapping belongs to a different service or version")
            refs = {e["id"] for e in snapshot["evidence"]}
            require(isinstance(reviewed["mappings"], list) and all(
                item["status"] in ("reviewed", "extracted") and item["evidence_id"] in refs
                for item in reviewed["mappings"]), "unapproved mapping or unknown evidence")
            extra["mappings"] = reviewed["mappings"]
        dump(output / "evidence.json", extra)
        hashes["evidence.json"] = digest(output / "evidence.json")
    dump(output / "manifest.json", {
        "service": snapshot["service"], "repo": snapshot["repo"], "commit": snapshot["commit"],
        "extractor": snapshot["extractor"], "schema_version": snapshot["schema_version"],
        "coverage_gaps": len(snapshot["coverage_gaps"]), "codegraph": stats,
        "run": run, "content_digest": content_digest(snapshot),
        "dogstack": {"state": "complete"},
        "sha256": {"snapshot.json": snapshot_sha, **hashes},
    })


def propose(snapshot, args, root, analyze, output):
    # The approved executable receives only missing descriptions and their source references.
    refs = {e["id"]: e for e in snapshot["evidence"]}
    candidates = []
    allowed = set()
    for entity in snapshot["entities"]:
        missing = [f for f in ("summary", "keywords") if not entity.get(f)
                   and entity.get("field_sources", {}).get(f) not in {"declared", "reviewed"}]
        locations = [{"file": refs[key]["file"], "line": refs[key]["line"]}
                     for key in entity["evidence_ids"] if "line" in refs[key]]
        if missing and locations:
            candidates.append({"kind": entity["kind"], "id": entity["id"], "title": entity["title"],
                               "missing": missing, "locations": locations})
            for field in missing:
                for loc in locations:
                    allowed.add((entity["kind"], entity["id"], field, loc["file"], loc["line"]))
    if not candidates:
        dump(output / "proposals.json", {"entries": []})
        return
    packet = {"service": args.service, "commit": args.commit, "candidates": candidates}
    env = {k: v for k, v in os.environ.items() if k.startswith("BH_AI_") or k in
           ("PATH", "HOME", "TMPDIR", "LANG", "SSL_CERT_FILE", "PYTHONDONTWRITEBYTECODE")}
    reply = run_json([args.agent], input=json.dumps(packet).encode(), timeout=120, env=env)
    require(isinstance(reply, dict) and set(reply) == {"entries"} and isinstance(reply["entries"], list),
            "invalid AI proposal")
    for entry in reply["entries"]:
        require(isinstance(entry, dict) and set(entry) == {"kind", "id", "field", "file", "line", "status", "value"},
                "unapproved AI metadata")
        key = tuple(entry[k] for k in ("kind", "id", "field", "file", "line"))
        require(entry["status"] == "ai_proposed" and key in allowed, "unapproved AI metadata")
    # --enrich writes only inside this disposable checkout. Never import its snapshot.
    run_json([*analyze, "--enrich", "-"], input=json.dumps(reply).encode())
    dump(output / "proposals.json", reply)
    if reply["entries"]:
        shutil.copyfile(root / ".dogstack" / "metadata.yaml", output / "metadata.proposed.yaml")


def generate(args):
    require(not args.bundle.exists(), "use a new output directory for each build or proposal")
    args.bundle.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory(dir=args.bundle.parent) as stage:
        root, output = Path(temp).resolve(), Path(stage) / "result"
        output.mkdir()
        checkout(args.root, args.commit, root)
        analyze = ["dogstack", "analyze", "--root", root, "--commit", args.commit,
                   "--service", args.service, "--repo", args.repo]
        if args.config:
            config = (root / args.config).resolve()
            require(config.is_relative_to(root) and config.is_file(), "invalid extractor config path")
            analyze += ["--config", config]
        if args.framework == "spring":
            analyze += ["--openapi", args.openapi, "--java-root", args.java_root]
        try:
            snapshot = run_json(analyze)
            verify(snapshot, args)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            if args.job == "build":
                stats, hashes = graph_manifest(root, output)
                dump(output / "manifest.json", {
                    "service": args.service, "repo": args.repo, "commit": args.commit,
                    "dogstack": {"state": "unavailable"}, "codegraph": stats, "sha256": hashes,
                })
                output.rename(args.bundle)
            raise
        if args.job == "propose":
            propose(snapshot, args, root, analyze, output)
        else:
            write_bundle(snapshot, root, output, run=args.bundle.name, with_sources=args.include_sources,
                         mappings=args.mappings, incidents=args.incidents)
        output.rename(args.bundle)


def check_bundle(args):
    # Only accept artifacts from a trusted build. Checksums catch transfer mistakes.
    path = args.bundle / "manifest.json"
    require(not path.is_symlink(), "linked manifest")
    manifest = json.loads(path.read_bytes())
    require(manifest["dogstack"]["state"] == "complete", "Dogstack snapshot unavailable")
    verify(manifest, args)
    state = manifest["codegraph"]["index"]["state"]
    require(state in ("complete", "unavailable"), "unexpected CodeGraph status")
    files = {"snapshot.json", "codegraph.db"} if state == "complete" else {"snapshot.json"}
    if "evidence.json" in manifest["sha256"] or (args.bundle / "evidence.json").exists():
        files.add("evidence.json")
    require(set(manifest["sha256"]) == files, "artifact list differs from index status")
    if state == "unavailable":
        require(not (args.bundle / "codegraph.db").exists(), "unexpected CodeGraph file")
    for name in files:
        path = args.bundle / name
        require(not path.is_symlink() and digest(path) == manifest["sha256"][name],
                f"artifact mismatch: {name}")
    snapshot = args.bundle / "snapshot.json"
    data = json.loads(snapshot.read_bytes())
    verify(data, args)
    require(manifest["run"] == args.bundle.name and manifest["content_digest"] == content_digest(data),
            "wrong run or snapshot digest")
    if "evidence.json" in files:
        extra = json.loads((args.bundle / "evidence.json").read_bytes())
        require(extra["service"] == args.service and extra["commit"] == args.commit and
                extra["snapshot_sha256"] == manifest["sha256"]["snapshot.json"], "wrong evidence")
        check_records(data, extra.get("incident", []))
        base = args.bundle.resolve() / "source"
        for name, sha in extra["sources"].items():
            path = base / name
            require(not Path(name).is_absolute() and path.resolve() == path and path.is_relative_to(base)
                    and digest(path) == sha, "source mismatch")
    return state, manifest["content_digest"]


def selection_path(args):
    version = args.bundle.parent
    require(version.name == args.commit and version.parent.name == args.service
            and re.fullmatch(r"[A-Za-z0-9_-]+", args.bundle.name), "unexpected service/commit/run path")
    return version / ("published.json" if args.job == "release" else "preview.json")


def select_run(args, target, state):
    # A degraded retry must not displace a working graph for this commit.
    if state != "complete" and target.exists():
        return
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        pointer = Path(temp) / "selected"
        dump(pointer, {"run": args.bundle.name, "manifest_sha256": digest(args.bundle / "manifest.json")})
        pointer.replace(target)


def publish(args):
    state, expected_digest = check_bundle(args)
    target = selection_path(args) if args.select else None
    jobs = []
    if args.job in ("preview", "release"):
        jobs.append(("import", args.bundle / "snapshot.json"))
    if args.job == "release":
        jobs.append(("promote", "--service", args.service, "--commit", args.commit))
    if args.job == "embed" or args.job == "release" and not args.skip_embed:
        jobs.append(("embed", "--service", args.service, "--commit", args.commit))
    for command in jobs:
        if command[0] == "embed":
            for var in ("DOGSTACK_EMBED_BASE_URL", "DOGSTACK_EMBED_MODEL", "DOGSTACK_EMBED_DIMENSIONS"):
                require(os.getenv(var), f"missing {var}, released without embedding update")
        result = run_json(["dogstack", *command])
        require(result["status"] == "complete", f"{command[0]} did not complete")
        if command[0] in ("import", "promote"):
            ref = result["snapshot"]
            require((ref["service"], ref["commit"], ref["content_digest"]) == (args.service, args.commit, expected_digest),
                    f"{command[0]} returned the wrong snapshot")
            if args.select and (command[0] == "promote" or args.job == "preview"):
                select_run(args, target, state)
        print(f"{args.service}@{args.commit} {command[0]} complete")
    require(state == "complete" or args.job == "embed",
            "CodeGraph unavailable, retry build in a new bundle")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("framework", choices=("nuxt", "spring"))
    parser.add_argument("job", choices=("build", "verify", "propose", "preview", "release", "embed"))
    parser.add_argument("--service", required=True)
    parser.add_argument("--repo", required=True, help="canonical repository ID without credentials")
    parser.add_argument("--commit", required=True, help="full Git SHA")
    parser.add_argument("--bundle", type=Path, required=True, help="private, job-specific directory")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="service directory in Git checkout")
    parser.add_argument("--config", help="committed config relative to the service")
    parser.add_argument("--openapi", default="openapi.json")
    parser.add_argument("--java-root", default="src/main/java")
    parser.add_argument("--agent", type=Path, help="absolute path to an approved AI adapter")
    parser.add_argument("--mappings", type=Path, help="reviewed service and commit specific mappings")
    parser.add_argument("--select", action="store_true", help="atomically select this run after import or promotion")
    parser.add_argument("--skip-embed", action="store_true", help="publish lexical knowledge only")
    parser.add_argument("--incidents", action="store_true", help="index incident evidence before first import")
    parser.add_argument("--include-sources", action="store_true",
                        help="copy referenced Vue, JS, TS and Java files into a private build bundle")
    args = parser.parse_args()
    require(re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", args.commit), "invalid Git SHA")
    require(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", args.service), "invalid service")
    require(not args.skip_embed or args.job == "release", "--skip-embed requires release")
    require(not args.select or args.job in ("preview", "release"), "--select requires preview or release")
    require(not (args.include_sources or args.mappings or args.incidents) or args.job == "build", "build options only")
    for name in (args.java_root, args.openapi):
        require(not Path(name).is_absolute() and ".." not in Path(name).parts, "invalid input path")
    os.umask(0o077)
    if args.job == "propose":
        require(args.agent and args.agent.is_absolute(), "propose requires --agent")
    if args.job in ("build", "propose"):
        generate(args)
    else:
        publish(args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, sqlite3.Error) as error:
        sys.exit(f"index job failed: {error}")
