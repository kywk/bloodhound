"""Local incident evidence. A link describes one observation, never a runtime join."""

import hashlib
from pathlib import Path
import re


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _existing(snapshot, proofs):
    for item in snapshot.get("relations", ()):
        kind = item["kind"]
        if kind not in ("uses", "call") or item.get("origin") == "ai_proposed":
            continue
        ids = item["evidence_ids"]
        if not ids or not all(key in proofs for key in ids):
            continue
        # Spring includes the helper path before the outbound site.
        for key in (ids[-1:] if kind == "call" else ids):
            yield dict(kind="outbound_call" if kind == "call" else "api_call",
                       basis=kind, evidence_id=key, source=item["source"]["id"],
                       target=item["target"]["id"])
    for gap in snapshot.get("coverage_gaps", ()):
        kind = gap["kind"]
        if kind not in {"dynamic_call", "dynamic_url", "unmapped_call", "unmapped_service",
                        "non_http", "call_depth", "ambiguous_method"}:
            continue
        ids = gap["evidence_ids"]
        if ids:
            key = ids[0] if kind in {"dynamic_call", "unmapped_call"} else ids[-1]
            if key in proofs:
                yield dict(kind="gap", basis=kind, evidence_id=key)


# Replace literals with numbered tokens before matching syntax. Keep line numbers
# intact, including across comments, template strings and Java text blocks.
_TOKEN = re.compile(r"""//[^\n]*|/\*.*?(?:\*/|\Z)|<!--.*?(?:-->|\Z)|"""
                    r'''""".*?(?:"""|\Z)|`(?:\\.|[^`\\])*(?:`|\Z)|'''
                    r"""(["'])(?:\\.|(?!\1)[^\\\n])*\1""", re.S)
_LITERAL = r'"\d+"'
_FIELD = r'[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*'
_TRACE = r'(?:traceId|trace_id|correlationId|requestId)'
_HEADER = re.compile(r'(?:X-)?(?:Trace-?Id|Correlation-?Id|Request-?Id|traceparent)', re.I)
_READ = rf'(?:{_FIELD}\.)?(?:getHeader|headers\.get)\(\s*({_LITERAL})\s*\)'


def _mask(source):
    strings = {}

    def replace(match):
        raw = match[0]
        token = " "
        if raw[0] in ("'", '"') and not raw.startswith('"""') and "\n" not in raw:
            token = f'"{len(strings)}"'
            strings[token] = raw[1:-1]
        return token + "\n" * raw.count("\n")

    return _TOKEN.sub(replace, source), strings


def _frontend(text, strings):
    display = rf'\b(?:showError|alert|toast\.error|message\.error)\s*\(\s*({_LITERAL})\s*\)'
    paired = set()
    for match in re.finditer(rf'\b(?:errorCode|code)\s*===?\s*({_LITERAL})?', text):
        code = strings.get(match[1], "")
        tail = text[match.end():]
        if not re.fullmatch(r'[A-Z0-9][A-Z0-9_.-]{1,63}', code) or re.match(r'\s*\+', tail):
            yield match.start(), dict(kind="gap", basis="dynamic_error_code")
            continue
        item = dict(kind="frontend_error", basis="literal_code", code=code)
        guard = re.search(rf'\bif\s*\(\s*(?:{_FIELD}\.)?$', text[:match.start()])
        body = re.match(r'\s*\)\s*\{?\s*(?:return\s+)?', tail)
        if guard and body:
            message = re.compile(display).match(text, match.end() + body.end())
            if message:
                paired.add(message.start())
                item.update(basis="guarded_message", message_sha256=_digest(strings[message[1]]))
        yield match.start(), item
    for match in re.finditer(display, text):
        if match.start() in paired:
            continue
        # A generic display string cannot identify an upstream service.
        yield match.start(), dict(kind="gap", basis="unattributed_message",
                                  message_sha256=_digest(strings[match[1]]))
    for match in re.finditer(rf'\b({_TRACE})\.(slice|substring|substr)\(([^()]*)\)', text, re.I):
        args = match[3].strip()
        prefix = re.fullmatch(r'0\s*,\s*([1-9]\d{0,2})', args)
        suffix = re.fullmatch(r'-([1-9]\d{0,2})', args) if match[2] != "substring" else None
        if prefix or suffix:
            yield match.start(), dict(kind="trace_extract", basis=match[2], field=match[1],
                                      part="prefix" if prefix else "suffix", length=int((prefix or suffix)[1]))
        else:
            yield match.start(), dict(kind="gap", basis="unresolved_trace_slice")


def _messages(text, strings):
    pattern = (r'\b(?:kafkaTemplate|rabbitTemplate|jmsTemplate)\.(?:send|convertAndSend)\s*\('
               r'|@(?:Kafka|Rabbit|Jms)Listener\s*\(')
    for match in re.finditer(pattern, text):
        listener = match[0].startswith("@")
        end = text.find(")", match.end())
        if end < 0:
            continue
        args = text[match.end():end]
        if listener:
            channel = re.search(rf'\b(?:topics|queues|destination)\s*=\s*({_LITERAL})\s*(?:,|$)', args)
        else:
            channel = re.fullmatch(rf'\s*({_LITERAL})\s*,\s*({_FIELD})\s*', args)
        if not channel or not re.fullmatch(r'[\w.-]{1,249}', strings[channel[1]]):
            yield match.start(), dict(kind="gap", basis="dynamic_listener" if listener else "dynamic_send")
            continue
        item = dict(kind="message_receive" if listener else "message_send",
                    basis="listener" if listener else "template_call", channel=strings[channel[1]])
        if listener:
            parameter = re.match(r'\s*(?:public\s+)?void\s+\w+\s*\(\s*(?:@Payload\s+)?\w+\s+(\w+)\s*[,)]',
                                 text[end + 1:])
            if parameter:
                item["field"] = parameter[1]
        else:
            item["field"] = channel[2]
        yield match.start(), item


def _traces(text, strings):
    for match in re.finditer(rf'\b{_READ}|@RequestHeader\(\s*(?:value\s*=\s*)?({_LITERAL})\s*\)', text):
        name = strings[match[1] or match[2]]
        if _HEADER.fullmatch(name):
            yield match.start(), dict(kind="trace_receive", basis="header_read", field=name)
    write = rf'\b(?:setHeader|addHeader|headers\.set|headers\.add)\(\s*({_LITERAL})\s*,\s*'
    for match in re.finditer(write, text):
        name = strings[match[1]]
        if not _HEADER.fullmatch(name):
            continue
        value = text[match.end():]
        read = re.match(_READ + r'\s*\)', value)
        # Accept a local alias only in the immediately preceding assignment.
        alias = re.match(r'([A-Za-z_]\w*)\s*\)', value)
        if alias:
            read = re.search(rf'(?<![\w.]){alias[1]}\s*=\s*{_READ}\s*;\s*(?:{_FIELD}\.)?$', text[:match.start()])
        if read and _HEADER.fullmatch(strings[read[1]]):
            item = dict(kind="trace_forward", basis="header_copy", source_field=strings[read[1]], field=name)
        elif re.match(r'UUID\.randomUUID\(\)(?:\.toString\(\))?\s*\)', value):
            item = dict(kind="trace_reissue", basis="generated_uuid", field=name)
        else:
            item = dict(kind="gap", basis="unresolved_trace_source", field=name)
        yield match.start(), item


def _owners(entities, line):
    """Prefer the page, then the innermost callable, over the class or module around it."""
    features = [e for e in entities if e["kind"] == "feature"]
    if features:
        return features
    inside = [e for e in entities if e["range"][0] <= line <= e["range"][1]
              and (e.get("symbol_kind") not in ("class", "interface", "component", "module")
                   or ":incident:" in e["id"])]
    size = min((e["range"][1] - e["range"][0] for e in inside), default=0)
    return [e for e in inside if e["range"][1] - e["range"][0] == size]


def enrich(snapshot: dict, root: Path) -> list[dict]:
    """Return sidecar records and bind new source positions to v3 entities in place."""
    root = root.resolve()
    proofs = {p["id"]: p for p in snapshot["evidence"]}
    links = list(_existing(snapshot, proofs))
    owners = {}
    for entity in snapshot["entities"]:
        if entity["kind"] == "symbol":
            owners.setdefault(entity["file"], []).append(entity)
        elif entity["kind"] == "feature":
            for file in {proofs[k]["file"] for k in entity["evidence_ids"] if k in proofs}:
                owners.setdefault(file, []).append(entity)
    files = {p["file"] for p in proofs.values()} | owners.keys()
    # Listener methods need not be reachable from any REST controller.
    if snapshot.get("extractor", {}).get("name") == "dogstack-spring":
        java = root / "src/main/java"
        if java.resolve() == java:
            files.update(str(p.relative_to(root)) for p in java.rglob("*.java"))
    for file in sorted(files):
        path = root / file
        if (path.suffix not in {".java", ".vue", ".ts", ".js"} or Path(file).is_absolute()
                or path.resolve() != path or not path.is_file()):
            continue
        text, strings = _mask(path.read_text(encoding="utf-8"))
        scan = _messages if path.suffix == ".java" else _frontend
        for offset, item in (*scan(text, strings), *_traces(text, strings)):
            line = text.count("\n", 0, offset) + 1
            candidates = _owners(owners.get(file, ()), line)
            if len(candidates) > 1:
                continue
            key = "incident:" + _digest(f"{file}:{line}")
            proof = dict(id=key, file=file, line=line, method="incident-source")
            if key in proofs and proofs[key] != proof:
                raise ValueError("incident evidence ID collision")
            if key not in proofs:
                proofs[key] = proof
                snapshot["evidence"].append(proof)
            if candidates:
                owner = candidates[0]
            else:
                owner = dict(kind="symbol", id=f"{snapshot['service']}:{key}", file=file,
                             symbol=Path(file).stem, title=Path(file).stem, symbol_kind="module",
                             language=path.suffix[1:], signature="", range=[line, line],
                             summary="", keywords=[], audiences=[], evidence_ids=[])
                snapshot["entities"].append(owner)
                owners.setdefault(file, []).append(owner)
            if key not in owner["evidence_ids"]:
                owner["evidence_ids"].append(key)
            links.append(dict(item, evidence_id=key, source=owner["id"]))
    return links
