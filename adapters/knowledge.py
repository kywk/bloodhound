"""One audited Raggle read for the Bloodhound subprocess protocol."""

import json
import os
import re
import sys
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path

if __package__:
    from . import internals
    from .ci_evidence import SHA, bundle_for, enrich
    from .gaps import Gap, listed
else:
    import internals
    from ci_evidence import SHA, bundle_for, enrich
    from gaps import Gap, listed


KINDS = ("operation", "feature", "schema_field")
RELATIONS = ("uses", "call", "supplies", "forward", "derive", "validate", "read", "deserialize")
# How the call graph reads each relation. Earlier entries win when edges merge.
CALL, FLOW, SUPPLY = "call", "flow", "supply"
STRENGTH = (CALL, FLOW, SUPPLY)
LIMIT = 5000


def nonempty(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError
    return value


def select_versions(client, db, reader, site, request, gaps):
    services = site["services"]
    pins = request.get("versions")
    if pins is None:
        pins = {}
    if not isinstance(services, list) or not services or not isinstance(pins, dict):
        raise ValueError
    if pins.keys() - set(services):
        raise ValueError
    environment = nonempty(request["environment"])
    stamp = request.get("at")
    if stamp and not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)", stamp):
        raise ValueError
    at = datetime.fromisoformat(stamp) if stamp else datetime.now(UTC)

    for service in dict.fromkeys(services):
        if service in (".", "..") or not re.fullmatch(r"[A-Za-z0-9_.-]+", service):
            raise ValueError
        if service in pins:
            commits = pins[service]
            if not isinstance(commits, list) or not commits:
                raise ValueError
        else:
            result = client.resolve_deployment(db, reader, service=service, environment=environment, at=at)
            commits = [item.commit for item in result.candidates if item.snapshot is not None]
            if not result.candidates:
                gaps.add(Gap("gap_deployment_missing"))
            if len(commits) != len(result.candidates):
                gaps.add(Gap("gap_snapshot_missing"))
        for commit in sorted(set(commits)):
            if not SHA.fullmatch(commit):
                raise ValueError
            yield service, commit


def discover(client, db, reader, versions, query, mode, gaps):
    """Only visible hits may seed a graph. Pin every graph to the same set."""
    if mode not in ("hybrid", "lexical"):
        raise ValueError
    snapshots, roots, ranks = {}, {}, {}
    for service, commit in versions:
        scope = dict(service=service, commit=commit)
        for kind in KINDS:
            hits = client.find(db, reader, **scope, kind=kind, filters={}, limit=LIMIT + 1).hits
            if len(hits) > LIMIT:
                gaps.add(Gap("gap_entity_limit"))
            for hit in hits[:LIMIT]:
                snapshots[service, commit] = hit.snapshot
                roots.setdefault((service, kind, hit.id), set()).add(hit.snapshot)
        if (service, commit) not in snapshots:
            gaps.add(Gap("gap_version_empty"))
        elif query:
            result = client.search(db, reader, **scope, text=query, mode=mode, limit=100)
            if result.degraded:
                gaps.add(Gap("gap_text_search_only"))
            for rank, hit in enumerate(result.hits):
                ranks[hit.snapshot, hit.kind, hit.id] = rank

    return snapshots, roots, ranks


def collect(client, db, reader, snapshots, roots, ranks, bundles, gaps):
    # A foreign snapshot may own an outgoing field relation. Skip duplicate
    # response fields only when every selected snapshot was verified.
    paired = len(bundles) == len(snapshots) and all(bundles.values())
    linked = {key for bundle in bundles.values() if bundle for key in bundle.referenced}
    nodes, relations = {}, {}
    for (service, kind, identifier), expected in roots.items():
        if (paired and kind == "schema_field" and (service, identifier) not in linked
                and all(identifier in bundles[ref].embedded and (ref, kind, identifier) not in ranks
                        for ref in expected)):
            continue
        result = client.graph(
            db, reader, service=service, kind=kind, entity_id=identifier,
            versions=list(snapshots.values()), direction="outgoing",
            relation_kinds=RELATIONS, max_depth=1,
        )
        if {root.snapshot for root in result.roots} != expected:
            # A read was revoked or the selected snapshots have changed.
            raise PermissionError
        for node in result.nodes:
            if node.entity is not None:
                nodes[node.ref] = node.entity
        for gap in result.coverage_gaps:
            ref = gap.snapshot
            gaps.add(Gap("gap_extraction_unresolved", service=ref.service, version=ref.commit, kind=gap.kind))
        for path in result.paths:
            for edge in path.relations:
                relations[edge.snapshot, edge.ordinal, edge.source, edge.target] = edge
    return nodes, relations.values()


def operations_for(nodes, ranks):
    operations = {}
    fields = {}
    for ref, entity in nodes.items():
        if ref.kind == "schema_field":
            continue
        attrs = entity["attributes"]
        ui = ref.kind == "feature"
        key = ref.snapshot, ref.id
        operations[key] = dict(
            id=ref.id, service=ref.snapshot.service, protocol="ui" if ui else "http",
            name=entity["title"] if ui else ref.id.partition(":")[2],
            version=ref.snapshot.commit,
        )
        fields[key] = {
            ("input", p["name"]): p.get("type", "unknown") for p in attrs.get("params", ())
        }
        for field in attrs.get("response_fields", ()):
            fields[key]["output", field["path"]] = field["type"]
    for ref, entity in nodes.items():
        if ref.kind != "schema_field":
            continue
        attrs = entity["attributes"]
        key = ref.snapshot, attrs["operation_id"]
        if key in operations:
            fields[key][attrs["direction"], attrs["path"]] = attrs["type"]
            rank = ranks.get((ref.snapshot, ref.kind, ref.id), LIMIT)
            ranks[key] = min(rank, ranks.get(key, LIMIT))
    for key, op in operations.items():
        op["fields"] = [
            dict(direction=direction, path=path, type=label)
            for (direction, path), label in sorted(fields[key].items())
        ]

    def order(key):
        snapshot, identifier = key
        kind = "feature" if operations[key]["protocol"] == "ui" else "operation"
        rank = min(ranks.get(key, LIMIT), ranks.get((snapshot, kind, identifier), LIMIT))
        return rank, identifier, snapshot.commit

    for key in operations:
        if order(key)[0] < LIMIT:
            operations[key]["searchHit"] = True
    return {key: operations[key] for key in sorted(operations, key=order)}


def convert(relation, nodes, operations, bundles, gaps, symbol_range=None):
    """Raggle calls point upstream. Field flow already points downstream."""
    call = relation.kind in ("uses", "call")
    source, target = (relation.target, relation.source) if call else (relation.source, relation.target)
    if source not in nodes or target not in nodes or relation.origin == "ai_proposed":
        return
    src, dst = nodes[source]["attributes"], nodes[target]["attributes"]
    upstream = operations.get((source.snapshot, src.get("operation_id", source.id)))
    consumer = operations.get((target.snapshot, dst.get("operation_id", target.id)))
    if not upstream or not consumer:
        gaps.add(Gap("gap_relation_unreadable"))
        return
    if relation.snapshot != target.snapshot:
        # Go resolves evidence against the consumer's service and version.
        gaps.add(Gap("gap_relation_foreign"))
        return
    if not relation.evidence or len(relation.evidence) != len(relation.evidence_ids):
        gaps.add(Gap("gap_relation_unproven"))
        return
    # Spring records the path through local helpers before the actual call.
    sites = relation.evidence[-1:] if relation.kind == "call" else relation.evidence
    for proof in sites:
        edge = {
            "from": upstream["id"], "to": consumer["id"], "version": consumer["version"],
            "upstream": upstream["version"],
            "direction": src.get("direction", "output"), "field": src.get("path", "*"),
            "use": "unknown", "relation": CALL if call else SUPPLY if relation.kind == "supplies" else FLOW,
            **{k: proof[k] for k in ("file", "line", "symbol") if k in proof},
        }
        if not call:
            if relation.kind == "supplies" and relation.origin in ("declared", "reviewed"):
                edge.update(use="request", target=relation.field_path)
            elif relation.kind in ("forward", "derive", "validate"):
                edge.update(use=relation.kind, target=dst["path"])
            yield edge
            continue
        bundle = bundles.get(target.snapshot)
        uses = list(enrich(bundle, proof, upstream, consumer, edge, gaps, symbol_range=symbol_range,
                           indirect=relation.kind == "call" and len(relation.evidence_ids) > 1))
        yield from uses or [edge]


def location(edge):
    return tuple(edge.get(k) for k in ("from", "to", "upstream", "version", "file", "line", "symbol"))


def merge(edges):
    """Drop repeats and generic edges covered by a specific use at the same place.

    The relation is not part of an edge's identity. It moves to the edges that
    stay, so the impact analysis still receives the same edges in the same order.
    """
    unique, calls = {}, set()
    for edge in edges:
        key = json.dumps({k: v for k, v in edge.items() if k != "relation"}, sort_keys=True)
        kept = unique.setdefault(key, edge)
        kept["relation"] = min(kept["relation"], edge["relation"], key=STRENGTH.index)
        if edge["relation"] == CALL:
            calls.add(location(edge))

    def specific(edge):
        return edge["field"] != "*" or edge["use"] != "unknown"

    covered = {location(e) for e in unique.values() if specific(e)}
    result = [e for _, e in sorted(unique.items()) if specific(e) or location(e) not in covered]
    for edge in result:
        if location(edge) in calls:
            edge["relation"] = CALL
    return result


def lookup_method(client, db, reader, consumer, proof):
    result = client.get(db, reader, service=consumer["service"], commit=consumer["version"],
                        kind="symbol", symbol=proof["symbol"])
    matches = []
    for entity in result.entities:
        attrs = entity["attributes"]
        start, end = attrs["range"]
        if (attrs["symbol_kind"] == "method" and attrs["file"] == proof["file"]
                and start <= proof["line"] <= end):
            matches.append((attrs["symbol"].rsplit("#", 1)[-1], start, end))
    return matches[0] if len(matches) == 1 else None


def read(client, db, reader, site, request):
    gaps = set()
    versions = select_versions(client, db, reader, site, request, gaps)
    snapshots, roots, ranks = discover(client, db, reader, versions, (request.get("query") or "").strip(),
                                       site.get("search_mode", "hybrid"), gaps)

    def symbol_range(consumer, proof):
        return lookup_method(client, db, reader, consumer, proof)

    with ExitStack() as stack:
        visible = {ref for (_, kind, _), refs in roots.items() if kind != "schema_field" for ref in refs}
        bundles = {ref: bundle_for(stack, site, reader.user_id, ref, gaps)
                   for ref in snapshots.values() if ref in visible}
        nodes, relations = collect(client, db, reader, snapshots, roots, ranks, bundles, gaps)
        operations = operations_for(nodes, ranks)
        edges = merge(edge for relation in relations
                      for edge in convert(relation, nodes, operations, bundles, gaps, symbol_range))
    return {"operations": list(operations.values()), "edges": edges, **listed(sorted(gaps))}


def run(site_file, request):
    import psycopg
    from raggle.access import ReaderIdentity
    from raggle.deployment import resolve_deployment
    from raggle.graph import graph
    from raggle.read import get
    from raggle.search import find, search
    from types import SimpleNamespace

    project = nonempty(request["project"])
    site = json.loads(Path(site_file).read_bytes())["projects"][project]
    reader = ReaderIdentity(
        consumer=nonempty(site["consumer"]), purpose=nonempty(site.get("purpose", "impact-analysis")),
        user_id=nonempty(request["user"]), project=nonempty(site.get("project", project)),
        workspace=nonempty(site["workspace"]),
    )
    client = SimpleNamespace(resolve_deployment=resolve_deployment, find=find, search=search, graph=graph, get=get)
    with psycopg.connect(nonempty(os.environ[site["dsn_env"]]), autocommit=True) as db:
        view = internals.read if request.get("view") == "internals" else read
        return view(client, db, reader, site, request)


if __name__ == "__main__":
    request = None
    try:
        request = json.load(sys.stdin)
        result = run(sys.argv[1], request)
    except Exception:
        # Do not include connection errors, file names, or denied identifiers.
        if isinstance(request, dict) and request.get("view") == "internals":
            result = internals.unavailable()
        else:
            result = {"operations": [], "edges": [], **listed([Gap("gap_adapter_failed")])}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
