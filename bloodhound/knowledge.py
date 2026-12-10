"""Read versioned Java evidence through Dogstack's authorized Python client."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
import re

from dogstack.access import ReaderIdentity
from dogstack.deployment import resolve_deployment
from dogstack.graph import graph
from dogstack.read import get
from dogstack.search import search
import psycopg

from .snapshot import FIELD_KEYWORD, OPERATION_KEYWORD, fingerprint, read_provenance


PURPOSE = "impact-analysis"
UNAVAILABLE = "所選範圍沒有可用的操作或版本。"
_SERVICE = re.compile(r"[A-Za-z0-9_.-]+")
_COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_RELATIONS = ("call", "read", "forward", "derive", "validate", "deserialize")


class KnowledgeUnavailable(ValueError):
    def __init__(self):
        super().__init__(UNAVAILABLE)


def reader_from_grant(grant, consumer, *, project=None, workspace=None):
    """Map a verified Corgi tool grant from the host to a fixed-purpose reader."""
    try:
        values = {key: grant[key] for key in ("user_id", "project", "workspace", "task")}
        expiry = grant["expires_at"]
        if isinstance(expiry, str):
            expiry = datetime.fromisoformat(expiry)
        if (any(not isinstance(value, str) or not value.strip() for value in values.values())
                or not isinstance(expiry, datetime) or expiry.utcoffset() is None or expiry <= datetime.now(UTC)
                or (project is not None and values["project"] != project)
                or (workspace is not None and values["workspace"] != workspace)):
            raise ValueError
    except (KeyError, TypeError, ValueError, OverflowError):
        raise PermissionError("工具授權無效。") from None
    return ReaderIdentity(
        consumer, PURPOSE, values["user_id"], values["project"], values["workspace"], values["task"], expiry,
    )


@dataclass(frozen=True)
class Version:
    service: str
    commit: str | None = None
    deployment: Deployment | None = None

    @classmethod
    def parse(cls, handle):
        service, sep, commit = handle.partition("@")
        if not _SERVICE.fullmatch(service) or (sep and not _COMMIT.fullmatch(commit)):
            raise KnowledgeUnavailable
        return cls(service, commit if sep else None)

    @property
    def handle(self):
        return f"{self.service}@{self.commit}" if self.commit else self.service


@dataclass(frozen=True)
class Deployment:
    environment: str
    at: datetime


@dataclass(frozen=True)
class Scope:
    versions: dict[str, Version]
    deployment: Deployment | None = None


@dataclass(frozen=True)
class Knowledge:
    snapshots: dict

    @classmethod
    def load(cls, connection, reader, scope):
        readers = {}
        pending = {}
        for handle, version in sorted(scope.versions.items()):
            deployment = scope.deployment or version.deployment
            if deployment is not None:
                selection = resolve_deployment(
                    connection, reader, service=version.service,
                    environment=deployment.environment, at=deployment.at,
                )
                candidates = [row for row in selection.candidates if version.commit in (None, row.commit)]
                if len(candidates) != 1:
                    raise KnowledgeUnavailable
                if candidates[0].snapshot is None:
                    pending[handle] = _pending(version, candidates[0].commit, deployment)
                    continue
                version = Version(version.service, candidates[0].commit)
            readers[handle] = _SnapshotReader(connection, reader, version)

        versions = tuple(dict.fromkeys(item.snapshot for item in readers.values()))

        @cache
        def read_graph(service, kind, identifier):
            return graph(
                connection, reader, service=service, kind=kind, entity_id=identifier,
                versions=versions, relation_kinds=_RELATIONS, direction="both",
            )

        for snapshot_reader in readers.values():
            snapshot_reader.read(read_graph)
        nodes = {key: node for item in readers.values() for key, node in item.nodes.items()}
        views = {handle: item.materialize(nodes) for handle, item in readers.items()}
        return cls({**views, **pending})


def _pending(version, commit, deployment):
    return {
        "service": version.service, "commit": commit, "indexed": False,
        "deployment": {"environment": deployment.environment, "at": deployment.at.isoformat()},
    }


def can_read(connection, reader, rows):
    """Recheck the pinned evidence references of a persisted report or job."""
    for row in rows:
        if not row["indexed"]:
            deployment = row["deployment"]
            resolution = resolve_deployment(
                connection, reader, service=row["service"], environment=deployment["environment"],
                at=datetime.fromisoformat(deployment["at"]),
            )
            if not any(candidate.commit == row["commit"] for candidate in resolution.candidates):
                return False
            continue
        for service, commit, digest, kind, identifier in row["authorization"]:
            result = get(connection, reader, service=service, commit=commit, kind=kind, entity_id=identifier)
            if result.snapshot is None or result.snapshot.content_digest != digest:
                return False
    return True


def _attributes(node):
    return node.entity["attributes"]


def _local_source(evidence, metadata):
    return {
        **{key: evidence[key] for key in ("file", "line", "symbol") if key in evidence},
        "method": "java-ast",
        **{key: metadata[key] for key in ("parameters", "projection", "expansions", "aliases") if key in metadata},
    }


def _key(ref):
    return ref.snapshot.service, ref.snapshot.commit, ref.kind, ref.id


def _authorization(node):
    ref = node.ref.snapshot
    return ref.service, ref.commit, ref.content_digest, node.ref.kind, node.ref.id


class _SnapshotReader:
    def __init__(self, connection, reader, version):
        found = search(
            connection, reader, text=OPERATION_KEYWORD, kind="operation",
            service=version.service, commit=version.commit, limit=10001,
        )
        if not found.hits:
            raise KnowledgeUnavailable
        if len(found.hits) > 10000:
            raise ValueError("所選服務的操作超過查詢上限。")
        self.snapshot = found.hits[0].snapshot
        fields = search(
            connection, reader, text=FIELD_KEYWORD, kind="schema_field",
            service=version.service, commit=self.snapshot.commit, limit=10001,
        )
        if len(fields.hits) > 10000:
            raise ValueError("所選服務的欄位超過查詢上限。")
        self.nodes = {}
        self.gaps = {}
        self.edges = {}
        self.roots = [("operation", hit.id) for hit in found.hits] + [("schema_field", hit.id) for hit in fields.hits]

    def read(self, read_graph):
        for kind, identifier in self.roots:
            result = read_graph(self.snapshot.service, kind, identifier)
            if not any(root.snapshot == self.snapshot for root in result.roots):
                raise KnowledgeUnavailable
            for node in result.nodes:
                if node.entity is not None:
                    self.nodes[_key(node.ref)] = node
            for gap in result.coverage_gaps:
                if gap.snapshot == self.snapshot:
                    self.gaps[gap.kind, gap.reason, gap.scope, tuple(item["id"] for item in gap.evidence)] = (
                        gap.evidence[0] if gap.evidence else None
                    )
            for path in result.paths:
                for edge in path.relations:
                    if edge.snapshot == self.snapshot:
                        self.edges.setdefault(edge.ordinal, edge)

    def materialize(self, nodes):
        ops = {}
        selected = defaultdict(list)
        related = set()
        for node in nodes.values():
            owned = node.ref.snapshot == self.snapshot
            if owned:
                related.add(_authorization(node))
            if node.ref.kind == "operation":
                identifier = node.ref.id
                if owned:
                    ops[identifier] = _operation(node)
            elif node.ref.kind == "schema_field":
                selected[_attributes(node)["operation_id"]].append(node)
        for identifier, operation in ops.items():
            for node in selected[identifier]:
                if node.ref.snapshot == self.snapshot:
                    _add_field(operation, node)
        aliases = {identifier: op["id"] for identifier, op in ops.items()}
        touched = {}

        def remote(identifier, ref):
            if identifier not in ops:
                node = nodes.get((ref.snapshot.service, ref.snapshot.commit, "operation", identifier))
                if node is None:
                    return None
                op = _operation(node, alias=identifier)
                for field in selected[identifier]:
                    if field.ref.snapshot == node.ref.snapshot:
                        _add_field(op, field)
                touched[identifier] = op
                related.add(_authorization(node))
            return aliases.get(identifier, identifier)

        relations = []
        for edge in self.edges.values():
            related.update(_authorization(nodes[_key(ref)]) for ref in (edge.source, edge.target) if _key(ref) in nodes)
            refs = {ref.id if ref.kind == "operation" else _attributes(nodes[_key(ref)])["operation_id"]: ref
                    for ref in (edge.source, edge.target) if _key(ref) in nodes}
            evidence = [(item, read_provenance(item)) for item in edge.evidence]
            sink_evidence = [_local_source(item, metadata) for item, metadata in evidence if metadata.get("request_sink")]
            for item, metadata in evidence:
                endpoints = metadata.get("relation")
                if not endpoints:
                    continue
                relation = {"kind": edge.kind, "evidence": _local_source(item, metadata)}
                if sink_evidence:
                    relation["sink_evidence"] = sink_evidence
                for name, endpoint in endpoints.items():
                    operation = endpoint["operation"]
                    if operation not in refs:
                        break
                    alias = remote(operation, refs[operation])
                    if alias is None:
                        break
                    relation[name] = dict(endpoint, operation=alias)
                else:
                    typed = next((nodes.get(_key(ref)) for ref in (edge.source, edge.target)
                                  if ref.kind == "schema_field" and ref.snapshot == self.snapshot
                                  and "@bloodhound-use/" in ref.id), None)
                    if typed is not None:
                        relation["consumer_type"] = (
                            _attributes(typed)["type"],
                            [_local_source(source, read_provenance(source)) for source in typed.evidence],
                        )
                    relations.append(relation)

        outgoing = {
            (fingerprint(canonical), call["evidence"]["parameters"].get("call_site")): canonical
            for canonical in (*ops, *touched)
            for call in relations if call["kind"] == "call"
            and call["target"]["operation"] == aliases.get(canonical, canonical)
        }
        for relation in relations:
            params = relation["evidence"].get("parameters", {})
            if "sink" in params:
                sink = params["sink"]
                target = outgoing.get((sink["operation"], sink.get("call_site")))
                if target is not None:
                    params["sink"] = dict(sink, operation=aliases.get(target, target))
                    destination = ops.get(target) or touched[target]
                    if sink["path"] not in destination["inputs"]:
                        destination["inputs"].append(sink["path"])
                else:
                    params["sink"] = {key: val for key, val in sink.items() if key != "operation"}

        coverage = []
        for key, item in self.gaps.items():
            kind, reason, ref, _ = key
            scope = None
            if ref is not None:
                node = nodes.get(_key(ref))
                if node is None:
                    continue
                identifier = ref.id if ref.kind == "operation" else _attributes(node)["operation_id"]
                scope = {"operation": aliases[identifier]}
            source = None
            if item is not None:
                metadata = read_provenance(item)
                source = _local_source(item, metadata)
                if remote_scope := metadata.get("remote_scope"):
                    target = outgoing.get((remote_scope["operation"], source["parameters"].get("call_site")))
                    if target is None:
                        continue
                    scope = dict(remote_scope, operation=aliases.get(target, target))
                elif position := metadata.get("scope"):
                    scope = dict(position, operation=aliases[position["operation"]])
            record = {"kind": kind, "reason": reason}
            if scope is not None:
                record["scope"] = scope
            if source is not None:
                record["evidence"] = source
            coverage.append(record)

        repos = {op["repo"] for op in ops.values() if op.get("repo")}
        return {
            "service": self.snapshot.service, "indexed": True, "commit": self.snapshot.commit,
            **({"repo": repos.pop()} if len(repos) == 1 else {}),
            "content_digest": self.snapshot.content_digest, "authorization": sorted(related),
            "operations": list(ops.values()) + list(touched.values()),
            "relations": relations, "coverage_gaps": coverage,
        }


def _operation(node, alias=None):
    attributes = _attributes(node)
    info = next((details["operation"] for source in node.evidence
                 if "operation" in (details := read_provenance(source))), {})
    details = {key: info[key] for key in ("version", "name", "repo") if key in info}
    return {
        "id": alias or info.get("alias", node.ref.id), "canonical_id": node.ref.id,
        "provider": node.ref.snapshot.service, "protocol": "http",
        "method": attributes["method"], "route": attributes["route"],
        "inputs": [], "outputs": [], "types": {}, **details,
    }


def _add_field(operation, node):
    field = _attributes(node)
    if field["path"].startswith("@bloodhound-use/"):
        return
    parts = next((data["parts"] for source in node.evidence if "parts" in (data := read_provenance(source))),
                 [field["path"]])
    direction = field["direction"]
    operation["inputs" if direction == "input" else "outputs"].append(parts)
    operation["types"][direction, tuple(parts)] = (
        field["type"], [_local_source(source, read_provenance(source)) for source in node.evidence],
    )


def connect(dsn):
    return psycopg.connect(dsn, autocommit=True)
