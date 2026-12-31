"""Call graph inside one operation, for readers of the project's source only."""

from contextlib import ExitStack

if __package__:
    from .ci_evidence import BAD_FILE, SHA, bundle_for
    from .gaps import Gap, listed
else:
    from ci_evidence import BAD_FILE, SHA, bundle_for
    from gaps import Gap, listed


KINDS = {"http": "operation", "ui": "feature"}
DEPTH, NODES, LINKS = 8, 300, 1000
COLUMNS = "id, kind, name, qualified_name, file_path, start_line, end_line"


def empty(state, *gaps):
    return {"state": state, "entry": 0, "truncated": False, "nodes": [], "links": [], **listed(gaps)}


def unavailable(code="internals_unavailable"):
    return empty("unavailable", Gap(code))


def safe(file):
    return (isinstance(file, str) and file and "\\" not in file and ":" not in file
            and not any(part in ("", ".", "..") for part in file.split("/")))


def node_at(graph, file, line):
    return graph.execute(
        f"""SELECT {COLUMNS} FROM nodes
            WHERE file_path = ? AND start_line <= ? AND end_line >= ?
              AND kind IN ('method', 'function', 'component', 'file')
            ORDER BY CASE kind WHEN 'component' THEN 1 WHEN 'file' THEN 2 ELSE 0 END,
                     end_line - start_line, start_line DESC, id LIMIT 1""", (file, line, line)).fetchone()


def entry_for(graph, evidence):
    """Proofs without a line describe a contract. Call scans describe a caller."""
    found = {}
    for proof in evidence:
        if ":call-scan:" in proof["id"] or type(proof.get("line")) is not int or not safe(proof.get("file")):
            continue
        row = node_at(graph, proof["file"], proof["line"])
        if row:
            found[row[0]] = row
    return next(iter(found.values())) if len(found) == 1 else None


def describe(row):
    _, kind, name, qualified, file, start, end = row
    # Components and files are qualified by their path, which is already listed.
    return {"name": name if kind in ("component", "file") else qualified, "kind": kind,
            "file": file, "line": start, "endLine": end}


def walk(graph, start):
    index, nodes, levels, links = {start[0]: 0}, [describe(start)], [0], {}
    queue, truncated, unsafe = [start[0]], False, False
    for position, source in enumerate(queue):  # grows while walking, breadth first
        rows = graph.execute(
            f"""SELECT e.line, e.provenance, {', '.join('n.' + c for c in COLUMNS.split(', '))}
                FROM edges e JOIN nodes n ON n.id = e.target
                WHERE e.source = ? AND e.kind = 'calls' ORDER BY e.line, n.id""", (source,))
        for line, provenance, *row in rows:
            target = row[0]
            if not safe(row[4]):
                unsafe = True
                continue
            pair = position, index.get(target)
            if pair not in links:
                if len(links) >= LINKS or pair[1] is None and (levels[position] >= DEPTH or len(nodes) >= NODES):
                    truncated = True
                    continue
                if pair[1] is None:
                    pair = position, len(nodes)
                    index[target] = pair[1]
                    nodes.append(describe(row))
                    levels.append(levels[position] + 1)
                    queue.append(target)
                links[pair] = {"caller": pair[0], "callee": pair[1], "basis": "inferred", "lines": []}
            link = links[pair]
            if not provenance:
                link["basis"] = "call"
            if line and line not in link["lines"]:
                link["lines"].append(line)
    return {"state": "available", "entry": 0, "truncated": truncated, "nodes": nodes, "links": list(links.values()),
            **listed([Gap("internals_location_unverified")] if unsafe else [])}


def read(client, db, reader, site, request):
    """Check in a fixed order, so a denied reader learns nothing about the index."""
    service, commit, kind = request["service"], request["version"], KINDS[request["protocol"]]
    if service not in site["services"] or not SHA.fullmatch(commit):
        return unavailable()
    result = client.get(db, reader, service=service, commit=commit, kind=kind, entity_id=request["operation"])
    if result.snapshot is None or len(result.entities) != 1:
        return unavailable()
    allowed = site.get("source_users", [])
    if not isinstance(allowed, list) or reader.user_id not in allowed:
        return empty("restricted")
    with ExitStack() as stack:
        bundle = bundle_for(stack, site, reader.user_id, result.snapshot, set())
        if not bundle or bundle.graph is None:
            return unavailable("internals_index_missing")
        try:
            start = entry_for(bundle.graph, result.entities[0]["evidence"])
            return walk(bundle.graph, start) if start else unavailable("internals_entry_unknown")
        except BAD_FILE:
            return unavailable()
