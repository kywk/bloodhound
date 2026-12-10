"""Project Java analysis facts onto Dogstack's snapshot contract."""

import hashlib
import json
import re

from dogstack.snapshot import validate_snapshot


OPERATION_KEYWORD = "bloodhound-java-operation"
FIELD_KEYWORD = "bloodhound-java-field"
PROVENANCE = "java-ast/bloodhound:"
_ATOM = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


def field_path(parts):
    result = ""
    for part in parts:
        if part is None:
            result += "[]"
        elif _ATOM.fullmatch(part):
            result += f".{part}" if result else part
        else:
            result += f"[{_canonical(part)}]"
    return result


def operation_id(operation):
    return f"{operation['provider']}:{operation['method']} {operation['route']}"


def field_id(identifier, direction, path):
    return f"{identifier}#{direction}/{path}"


def read_provenance(evidence):
    method = evidence["method"]
    return json.loads(method[len(PROVENANCE):]) if method.startswith(PROVENANCE) else {}


def _entity(kind, identifier, title, keywords, audiences, evidence_ids, **attributes):
    return {
        "kind": kind, "id": identifier, "title": title, "summary": "",
        "keywords": keywords, "audiences": audiences, "evidence_ids": evidence_ids,
        **attributes,
    }


class _Snapshot:
    def __init__(self, extraction, service, repo, audiences):
        self.extraction = extraction
        self.service = service
        self.repo = repo
        self.audiences = audiences
        self.entities = {}
        self.evidence = {}
        self.relations = []
        self.gaps = []
        self.sites = {
            (
                relation["source"]["operation"], relation["target"]["operation"],
                relation["evidence"]["parameters"].get("call_site"),
            ): relation["evidence"]
            for relation in extraction.relations.values() if relation["kind"] == "call"
        }

    def add_evidence(self, source, **details):
        location = {key: source[key] for key in ("file", "line", "symbol") if key in source}
        metadata = {key: source[key] for key in ("parameters", "projection", "expansions", "aliases") if key in source}
        metadata.update(details)
        location["method"] = PROVENANCE + _canonical(metadata)
        if source.get("projection"):
            location["projection"] = sorted({field_path(path) for path in source["projection"]})
        if source.get("aliases"):
            location["aliases"] = [
                {"path": field_path(row["path"]), "alias": field_path(row["alias"])} for row in source["aliases"]
            ]
        identifier = fingerprint(location)
        self.evidence[identifier] = {"id": identifier, **location}
        return identifier

    def operation(self, alias):
        return self.extraction.operations[alias]

    def reference(self, endpoint):
        operation = self.operation(endpoint["operation"])
        identifier = operation_id(operation)
        reference = {"kind": "operation", "id": identifier}
        if "path" in endpoint:
            reference = {"kind": "schema_field",
                         "id": field_id(identifier, endpoint["direction"], field_path(endpoint["path"]))}
        if operation["provider"] != self.service:
            reference["service"] = operation["provider"]
        return reference

    def add_operation(self, alias, location):
        operation = self.operation(alias)
        identifier = operation_id(operation)
        audiences = operation.get("audiences", self.audiences)
        source = self.add_evidence(location.evidence(), operation={
            "alias": alias, "repo": self.repo,
            **{key: operation[key] for key in ("version", "name") if key in operation},
        })
        if identifier in self.entities:
            raise ValueError(f"同一快照含重複的操作 {identifier}")
        self.entities[identifier] = _entity(
            "operation", identifier, f"{operation['method']} {operation['route']}", [OPERATION_KEYWORD],
            audiences, [source], method=operation["method"], route=operation["route"],
            effect=operation.get("effect", "write"),
        )
        for direction, collection in (("input", "inputs"), ("output", "outputs")):
            for parts in sorted(operation[collection], key=_canonical):
                path = field_path(parts)
                inference = self.extraction.field_sources.get((alias, direction, tuple(parts)), ())
                inferred = {name for name, _ in inference}
                declared = operation.get("field_types", {}).get(direction, {}).get(path)
                name = declared or (next(iter(inferred)) if len(inferred) == 1 else "unknown")
                sources = sorted({self.add_evidence(point.evidence(), parts=parts) for _, point in inference})
                if declared or not sources:
                    sources.append(self.add_evidence(location.evidence(), parts=parts))
                ref = self.reference({"operation": alias, "direction": direction, "path": parts})
                self.entities[ref["id"]] = _entity(
                    "schema_field", ref["id"], path, [FIELD_KEYWORD], audiences, sources, operation_id=identifier,
                    direction=direction, path=path, type=name,
                )

    def add_relation(self, relation):
        kind, source, target = (relation[key] for key in ("kind", "source", "target"))
        location = relation["evidence"]
        enum_values = location["parameters"].get("enum_values")
        if enum_values is not None:
            location = dict(location, parameters={key: value for key, value in location["parameters"].items()
                                                  if key != "enum_values"})
        semantic = {"source": self.endpoint(source), "target": self.endpoint(target)}
        sink_location = None
        if "sink" in location.get("parameters", {}):
            location = dict(location, parameters=dict(location["parameters"]))
            local_sink = location["parameters"]["sink"]
            sink_location = self.sites.get((source["operation"], local_sink["operation"], local_sink.get("call_site")))
            sink = self.endpoint(local_sink)
            location["parameters"]["sink"] = dict(sink, operation=fingerprint(sink["operation"]))
        evidence_id = self.add_evidence(location, relation=semantic)
        start, end = self.reference(source), self.reference(target)
        edge = {"kind": kind, "source": start, "target": end, "evidence_ids": [evidence_id]}
        if sink_location is not None:
            # The selected caller can prove the request site even if the destination
            # is outside the selected versions. Its route stays on the native call edge.
            source_position = {key: sink_location[key] for key in ("file", "line", "symbol") if key in sink_location}
            edge["evidence_ids"].append(self.add_evidence(source_position, request_sink=True))
        if kind != "call":
            if start["kind"] == "operation":
                edge["source"] = self.observation(source["operation"], target, evidence_id, location, enum_values)
            # The Java trace is consumer → provider. Response values flow in the opposite direction.
            if target["direction"] == "output" or not location["parameters"].get("call_site"):
                edge["source"], edge["target"] = edge["target"], edge["source"]
            edge["field_path"] = field_path(target["path"])
        self.relations.append(edge)

    def endpoint(self, endpoint):
        return dict(endpoint, operation=operation_id(self.operation(endpoint["operation"])))

    def observation(self, owner, target, evidence_id, location, enum_values):
        """Model a local read, validation or decoder input with no named wire output."""
        operation = self.operation(owner)
        identifier = operation_id(operation)
        path = f"@bloodhound-use/{evidence_id}"
        direction = "input" if target["direction"] == "output" else "output"
        entity_id = field_id(identifier, direction, path)
        name = "enum:" + _canonical(sorted(enum_values)) if enum_values else "unknown"
        evidence = self.add_evidence({key: location[key] for key in ("file", "line", "symbol") if key in location})
        self.entities[entity_id] = _entity(
            "schema_field", entity_id, "本機欄位觀測", [FIELD_KEYWORD], operation.get("audiences", self.audiences),
            [evidence], operation_id=identifier, direction=direction, path=path, type=name,
        )
        return {"kind": "schema_field", "id": entity_id}

    def add_gap(self, gap):
        scope = gap["scope"]
        ref = self.reference(scope)
        if "service" in ref:
            # Keep the gap on the local call owner. A reader can associate the remote
            # scope only after reading that call through Dogstack.
            site = gap["evidence"]["parameters"].get("call_site")
            call = next((relation for relation in self.extraction.relations.values()
                         if relation["kind"] == "call" and relation["target"]["operation"] == scope["operation"]
                         and relation["evidence"]["parameters"].get("call_site") == site), None)
            if call is None:
                return
            ref = self.reference(call["source"])
            remote = {**scope, "operation": fingerprint(operation_id(self.operation(scope["operation"])))}
            evidence_id = self.add_evidence(gap["evidence"], remote_scope=remote)
        else:
            evidence_id = self.add_evidence(gap["evidence"], scope=self.endpoint(scope))
        self.gaps.append({
            "kind": gap["kind"], "reason": gap["reason"], "scope": ref, "evidence_ids": [evidence_id],
        })


def build_snapshot(extraction, *, service, repo, commit, config_digest, audiences):
    builder = _Snapshot(extraction, service, repo, audiences)
    for alias, location in sorted(extraction.locations.items()):
        builder.add_operation(alias, location)
    for _, relation in sorted(extraction.relations.items()):
        builder.add_relation(relation)
    for _, gap in sorted(extraction.gaps.items()):
        builder.add_gap(gap)
    snapshot = {
        "schema_version": 2, "service": service, "repo": repo, "commit": commit,
        "extractor": {"name": "bloodhound-java", "version": "2.0.0"}, "config_digest": config_digest,
        "entities": list(builder.entities.values()),
        "evidence": list(builder.evidence.values()),
        "relations": builder.relations, "coverage_gaps": builder.gaps,
    }
    validate_snapshot(snapshot)
    return snapshot
