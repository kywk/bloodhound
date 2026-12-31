"""Pair trusted CI artifacts with a visible v3 snapshot, never use them as an ACL."""

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

if __package__:
    from .gaps import Gap
else:
    from gaps import Gap


USES = {"forward", "derive", "display", "branch", "request", "unknown",
        "strict", "tolerant", "ignore", "validate"}
SHA = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")
BAD_FILE = (OSError, ValueError, KeyError, TypeError, AttributeError, sqlite3.Error)


@dataclass
class Bundle:
    root: Path
    source_access: bool
    excerpts: bool
    graph: sqlite3.Connection | None = None
    mappings: list = field(default_factory=list)
    sources: dict = field(default_factory=dict)
    embedded: set = field(default_factory=set)
    referenced: set = field(default_factory=set)


def checked(root, name, sha=None):
    path = root / name
    if (not path.is_relative_to(root) or path.resolve() != path
            or ".." in path.parts or not path.is_file()):
        raise ValueError
    if sha is not None:
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
                raise ValueError
    return path


def directory(site, ref):
    explicit = site.get("bundles", {}).get(ref.service, {}).get(ref.commit)
    if explicit:
        return Path(explicit).resolve(strict=True)
    root = Path(site["bundle_root"]).resolve(strict=True)
    version = root / ref.service / ref.commit
    if version.resolve() != version:
        raise ValueError
    for marker in ("published.json", "preview.json"):
        if (version / marker).exists():
            selection = json.loads(checked(version, marker).read_bytes())
            name = selection["run"]
            if not re.fullmatch(r"[A-Za-z0-9_-]+", name) or not selection["manifest_sha256"]:
                raise ValueError
            run = version / name
            checked(run, "manifest.json", selection["manifest_sha256"])
            return run
    if (version / "manifest.json").is_file():
        return version
    # A retry is a separate build. Never guess which of two runs to use.
    run, = [p for p in version.iterdir() if not p.is_symlink() and (p / "manifest.json").is_file()]
    return run


def bundle_for(stack, site, user, ref, gaps):
    label = {"service": ref.service, "version": ref.commit}
    try:
        root = directory(site, ref)
        manifest = json.loads(checked(root, "manifest.json").read_bytes())
        hashes = manifest["sha256"]
        if not hashes["snapshot.json"]:
            raise ValueError
        data = checked(root, "snapshot.json", hashes["snapshot.json"]).read_bytes()
        snapshot = json.loads(data)
        canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        if (snapshot["schema_version"] != 3 or snapshot["service"] != ref.service
                or snapshot["commit"] != ref.commit
                or "sha256:" + hashlib.sha256(canonical.encode()).hexdigest() != ref.content_digest
                or any(snapshot[k] != manifest[k] for k in ("schema_version", "service", "commit", "repo", "extractor"))):
            raise ValueError
    except BAD_FILE:
        gaps.add(Gap("gap_ci_snapshot_unmatched", **label))
        return None

    allowed = site.get("source_users", [])
    readers = site.get("excerpt_users", [])
    bundle = Bundle(root, isinstance(allowed, list) and user in allowed,
                    isinstance(readers, list) and user in readers)
    # Standard Spring output fields duplicate their parent response schema.
    # This index can only remove redundant lookups, never create a node.
    schema = {(op["id"], f["path"], f["type"]) for op in snapshot["entities"]
              if op.get("kind") == "operation" for f in op.get("response_fields", ())}
    bundle.embedded = {e["id"] for e in snapshot["entities"] if e.get("kind") == "schema_field"
                       and e["direction"] == "output" and (e["operation_id"], e["path"], e["type"]) in schema}
    for relation in snapshot.get("relations", ()):
        src = relation["source"]
        if src["kind"] == "schema_field":
            bundle.referenced.add((src.get("service", ref.service), src["id"]))
    for gap in snapshot["coverage_gaps"]:
        scope = gap.get("scope")
        if scope and scope["kind"] == "schema_field":
            bundle.referenced.add((ref.service, scope["id"]))
    try:
        if manifest["codegraph"]["index"]["state"] != "complete" or not hashes["codegraph.db"]:
            raise ValueError
        db = checked(root, "codegraph.db", hashes["codegraph.db"])
        graph = stack.enter_context(closing(sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)))
        graph.execute("PRAGMA trusted_schema=OFF")
        graph.execute("PRAGMA query_only=ON")
        graph.execute("SELECT name, kind, file_path, start_line, end_line FROM nodes LIMIT 0")
        bundle.graph = graph
    except BAD_FILE:
        gaps.add(Gap("gap_ci_codegraph_missing", **label))

    try:
        if "evidence.json" in hashes or (root / "evidence.json").exists():
            extra = json.loads(checked(root, "evidence.json", hashes["evidence.json"]).read_bytes())
            if (extra["service"] != ref.service or extra["commit"] != ref.commit
                    or extra["snapshot_sha256"] != hashes["snapshot.json"]
                    or not isinstance(extra.get("sources", {}), dict)
                    or not isinstance(extra.get("mappings", []), list)):
                raise ValueError
            bundle.mappings = extra.get("mappings", [])
            bundle.sources = extra.get("sources", {})
    except BAD_FILE:
        gaps.add(Gap("gap_ci_mapping_unverified", **label))
    return bundle


def paths(operation, direction):
    return {f["path"] for f in operation["fields"] if f["direction"] == direction}


def reviewed(bundle, proof, upstream, consumer, edge, gaps):
    """A mapping may refine only its own authorized call and evidence site."""
    for item in bundle.mappings:
        if (not isinstance(item, dict) or item.get("evidence_id") != proof["id"]
                or item.get("from") != upstream["id"] or item.get("to") != consumer["id"]
                or item.get("status") not in ("reviewed", "extracted")):
            continue
        direction = item.get("direction", "output")
        name, use, target = item.get("field"), item.get("use"), item.get("target", "")
        group = item.get("group", "")
        if (not all(isinstance(s, str) for s in (name, use, target, group))
                or direction not in ("input", "output") or use not in USES
                or name != "*" and name not in paths(upstream, direction)
                or use in ("forward", "derive", "request") and not target and name != "*"
                or target and target != "*" and target not in paths(
                    consumer, "input" if use == "request" else "output")):
            gaps.add(Gap("gap_ci_mapping_mismatch"))
            continue
        result = dict(edge, direction=direction, field=name, use=use)
        if target:
            result["target"] = target
        if group:
            result["group"] = group
        # Only a reviewed mapping may assert that all parser and usage
        # conditions for exclusion have been checked.
        if item["status"] == "reviewed":
            if item.get("complete") is True and use in {"ignore", "strict", "tolerant"}:
                result["complete"] = True
            accepts = item.get("accepts")
            if isinstance(accepts, list) and accepts and all(isinstance(v, str) and v for v in accepts):
                result["accepts"] = accepts
        yield result


def method_at(graph, proof):
    if graph is None:
        return None
    return graph.execute(
        """SELECT name, start_line, end_line FROM nodes
           WHERE file_path = ? AND start_line <= ? AND end_line >= ?
             AND lower(kind) IN ('method', 'function')
           ORDER BY end_line - start_line, name LIMIT 1""",
        (proof["file"], proof["line"], proof["line"]),
    ).fetchone()


def vue_uses(lines, start, outputs):
    """Limit inference to a simple binding in script setup and direct template uses."""
    binding = re.fullmatch(r"\s*const\s+(\w+)\s*=\s*await\s+[\w.]+\([^;()]*\);?\s*", lines[start])
    if not binding or not any("<script setup" in line for line in lines[:start]):
        return
    var = re.escape(binding[1])
    expression = rf"\b{var}((?:\??\.\w+)+)"
    source = "\n".join(lines)
    template = re.search(r"<template(?:\s[^>]*)?>(.*?)</template>", source, re.DOTALL)
    if not template or re.search(rf"(?:v-for|v-slot|#\w+)\s*=\s*['\"][^'\"]*\b{var}\b", template[1]):
        return
    text = re.sub(r"<!--.*?-->", lambda m: "\n" * m[0].count("\n"), template[1], flags=re.DOTALL)
    for index, line in enumerate(text.split("\n"), start=source.count("\n", 0, template.start(1))):
        for use, pattern in (
            ("display", r"\{\{\s*" + expression + r"\s*\}\}"),
            ("branch", r"""v-(?:if|else-if|show)=["']\s*!?""" + expression + r"""\s*["']"""),
        ):
            for match in re.finditer(pattern, line):
                path = match[1].replace("?", "")[1:]
                if path in outputs:
                    yield index, dict(field=path, use=use)


def java_uses(lines, start, end, outputs, targets):
    """Conservative single-method cases. Do not infer from similarly named fields."""
    call = r"[\w.]+\([^;()]*\)"
    if re.fullmatch(rf"\s*return\s+{call};\s*", lines[start]):
        yield start, dict(field="*", use="forward", target="*")
        return
    binding = re.fullmatch(rf"\s*(?:final\s+)?[\w.<>]+\s+(\w+)\s*=\s*{call};\s*", lines[start])
    if not binding:
        return
    var = re.escape(binding[1])
    access = rf"{var}\.(\w+)(?:\(\))?"
    for index in range(start + 1, end):
        line = lines[index].strip()
        if "/*" in line or '"""' in line or re.search(rf"\b{var}\s*=(?!=)", line):
            break
        if line == f"return {binding[1]};":
            yield index, dict(field="*", use="forward", target="*")
            break
        branch = re.fullmatch(rf"if\s*\(\s*!?{access}\s*\)\s*\{{?", line)
        mapping = re.fullmatch(
            rf'return\s+Map\.of\("(\w+)",\s*{access}(\s*[-+*/]\s*\d+(?:\.\d+)?)?\);', line)
        if not branch and not mapping:
            continue
        member = branch[1] if branch else mapping[2]
        if member.startswith("get") and len(member) > 3 and member[3].isupper():
            member = member[3].lower() + member[4:]
        if member not in outputs:
            continue
        if branch:
            yield index, dict(field=member, use="branch")
        elif mapping[1] in targets:
            yield index, dict(field=member, use="derive" if mapping[3] else "forward", target=mapping[1])


def enrich(bundle, proof, upstream, consumer, edge, gaps, *, indirect=False, symbol_range=None):
    if not bundle:
        return
    yield from reviewed(bundle, proof, upstream, consumer, edge, gaps)
    file = proof["file"]
    if not bundle.source_access or file not in bundle.sources or "line" not in proof:
        return
    try:
        digest = bundle.sources[file]
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError
        if Path(file).is_absolute():
            raise ValueError
        path = checked(bundle.root, Path("source") / file, digest)
        lines = path.read_text(encoding="utf-8").splitlines()
        start = proof["line"] - 1
        if not 0 <= start < len(lines):
            raise ValueError
        outputs = paths(upstream, "output")
        if file.endswith(".vue") and consumer["protocol"] == "ui":
            uses = vue_uses(lines, start, outputs)
        elif file.endswith(".java") and not indirect and proof.get("symbol"):
            method = method_at(bundle.graph, proof)
            if not method and symbol_range:
                method = symbol_range(consumer, proof)
            if not method or method[2] > len(lines) or not proof["symbol"].endswith("#" + method[0]):
                gaps.add(Gap("gap_java_scope_unknown"))
                return
            uses = java_uses(lines, start, method[2], outputs, paths(consumer, "output"))
        else:
            return
        for index, flow in uses:
            result = dict(edge, line=index + 1, **flow)
            if bundle.excerpts:
                result["excerpt"] = lines[index].strip()[:240]
            yield result
    except BAD_FILE:
        gaps.add(Gap("gap_source_unverified"))
