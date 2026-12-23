"""Collect literal Java error sites for a Spring v3 snapshot, without executing source."""

from bisect import bisect_right
from collections import defaultdict
from pathlib import Path
import re


# Preserve offsets for Dogstack's file:owner#method@offset identities. Keep only
# code-shaped strings, and only interpret them in a declaration or argument.
_QUOTED = re.compile(
    r'//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)|"""(?:\\[\s\S]|(?!""")[\s\S])*?"""'
    r'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\''
)
_CODE = r'[A-Z][A-Z0-9]*(?:[_.-][A-Z0-9]+)*'
_LITERAL = re.compile(r'"(' + _CODE + r')"')
_FIELD = re.compile(r'\b(?:static\s+final|final\s+static)\s+String\s+([A-Z][A-Z0-9_]*)\s*=\s*([^;{}]+);')
_CLASS = re.compile(r'\b(?:class|enum|interface|record)\s+(\w+)')
_METHOD = re.compile(r'\b(\w+)\s*\((?:[^(){};]|\([^(){};]*\))*\)\s*(?:throws\s+[\w.,\s]+)?$')
_HANDLER = re.compile(r'@ExceptionHandler\s*\(\s*(?:value\s*=\s*)?([\w.]+)\.class\s*\)')
_CATCH = re.compile(r'\bcatch\s*\(\s*(?:final\s+)?([\w.]+)\s+\w+\s*\)$')
_EVENT = re.compile(r'[{};]|\bthrow\b|\breturn\b')
_NEW = re.compile(r'\s+new\s+([\w.]+)\s*\(\s*(?:([^,();{}]*)(?=[,)]))?')
_RETURN = re.compile(r'\s+(?:([\w.]+)\s*\(\s*)?([^,();{}]*)(?=[,);])')
_REF = re.compile(r'(?:(\w+)\.)?([A-Z][A-Z0-9_]*)')


def _mask(match):
    value = match[0]
    if _LITERAL.fullmatch(value):
        return value
    return ' ' * len(value) if value.startswith('/') else '?' * len(value)


def _sites(file, source):
    """Walk lexical scopes. Do not carry catch/handler context across braces."""
    text = _QUOTED.sub(_mask, source)
    lines = [m.start() for m in re.finditer('\n', source)]
    package = re.search(r'\bpackage\s+([\w.]+)\s*;', text)
    prefix = package[1] + '.' if package else ''
    stack = []
    owner = method = caught = None
    start = 0
    for event in _EVENT.finditer(text):
        pos = event.start()
        line = bisect_right(lines, pos) + 1
        if event[0] in ('throw', 'return'):
            if not method or (event[0] == 'return' and not caught):
                continue
            call = _NEW.match(text, event.end())
            if event[0] == 'return' and not call:
                if not method['handler']:
                    continue
                call = _RETURN.match(text, event.end())
            yield file, line, pos, owner, method, caught, event[0], call
            continue

        header = text[start:pos].rstrip()
        if event[0] == '{':
            stack.append((owner, method, caught))
            cls = _CLASS.search(header)
            if cls:
                owner, method, caught = prefix + cls[1], None, None
            elif owner and not method and (name := _METHOD.search(header)):
                offset = start + name.start()
                handler = _HANDLER.search(header)
                caught = handler[1] if handler else None
                method = dict(name=name[1], offset=offset, handler=bool(handler),
                              first=bisect_right(lines, offset) + 1)
            elif method and (catch := _CATCH.search(header)):
                caught = catch[1]
        elif event[0] == '}':
            if method and stack and stack[-1][1] is None:
                method['last'] = line
                # A parameter or local declaration may hide a class constant.
                method['shadowed'] = set(re.findall(
                    r'\b[\w$]+\s+([A-Z][A-Z0-9_]*)\s*(?=[=,);])', text[method['offset']:pos]))
            if stack:
                owner, method, caught = stack.pop()
        elif owner and not method and (field := _FIELD.search(text, start, event.end())):
            offset = field.start(1)
            yield file, bisect_right(lines, offset) + 1, offset, owner, None, None, 'field', field
        start = event.end()


def _files(root, symbols):
    # Use the standard production tree plus files indexed under a custom Java root.
    paths = set((root / 'src/main/java').rglob('*.java'))
    paths.update(root / s['file'] for s in symbols)
    for path in sorted(paths):
        if (path.is_relative_to(root) and path.resolve() == path and path.is_file()
                and path.suffix == '.java'):
            yield path.relative_to(root).as_posix(), path.read_text(encoding='utf-8')


def enrich(snapshot: dict, root: Path) -> list[dict]:
    """Add incident evidence in place. Newly discovered methods have no grants."""
    if snapshot.get('extractor', {}).get('name', 'dogstack-spring') != 'dogstack-spring':
        return []
    entities = snapshot['entities']
    symbols = [e for e in entities if e['kind'] == 'symbol' and e['language'] == 'java'
               and e['symbol_kind'] == 'method']
    by_method = defaultdict(list)
    for symbol in symbols:
        by_method[symbol['file'], symbol['symbol']].append(symbol)
    errors = {e['code']: e for e in entities if e['kind'] == 'error_code'}
    evidence = {e['id']: e for e in snapshot['evidence']}
    prior_relations = [r for r in snapshot['relations'] if r['kind'] == 'raises']
    prior_gaps = list(snapshot['coverage_gaps'])
    extras = []
    constants = defaultdict(list)
    sites = [site for file, source in _files(root.resolve(), symbols)
             for site in _sites(file, source)]

    def proof(file, line, pos, kind):
        key = f'java-{kind}:{file}:{pos}'
        if key not in evidence:
            evidence[key] = dict(id=key, file=file, line=line, method='java-' + kind)
            snapshot['evidence'].append(evidence[key])
        return key

    def gap(key):
        item = dict(kind='dynamic_error_code', reason='無法靜態確認 Java 錯誤碼', evidence_ids=[key])
        if item not in prior_gaps:
            snapshot['coverage_gaps'].append(item)

    def error(code, key, grants=None):
        if code not in errors:
            errors[code] = dict(kind='error_code', id=code, code=code, title=code, summary='',
                                keywords=[], evidence_ids=[], audiences=[])
            entities.append(errors[code])
        entry = errors[code]
        if grants is not None:
            if not entry['evidence_ids']:
                entry['audiences'] = list(grants.get('audiences', []))
            else:
                entry['audiences'] = sorted(set(entry.get('audiences', [])) & set(grants.get('audiences', [])))
            roles = set(entry.get('required_roles', [])) | set(grants.get('required_roles', []))
            if roles:
                entry['required_roles'] = sorted(roles)
        if key not in entry['evidence_ids']:
            entry['evidence_ids'].append(key)
        return entry['id']

    returns = []
    fields = []
    for file, line, pos, owner, _, _, kind, field in sites:
        if kind != 'field':
            continue
        literal = _LITERAL.fullmatch(field[2].strip())
        code = literal[1] if literal else None
        constants[owner, field[1]].append(code)
        if code:
            fields.append((file, line, pos, owner, field[1], code))
        elif 'ERROR' in field[1] or 'CODE' in field[1]:
            gap(proof(file, line, pos, 'definition'))

    for file, line, pos, owner, method, caught, kind, call in sites:
        if kind == 'field':
            continue
        key = proof(file, line, pos, kind)
        arg = call[2].strip() if call and call[2] else ''
        literal = _LITERAL.fullmatch(arg)
        code = literal[1] if literal else None
        if ref := _REF.fullmatch(arg):
            package, dot, _ = owner.rpartition('.')
            target = owner if not ref[1] else package + dot + ref[1]
            values = constants[target, ref[2]]
            shadowed = not ref[1] and ref[2] in method.get('shadowed', ())
            code = values[0] if len(values) == 1 and not shadowed else None
        if caught and (call or kind == 'return'):
            conversion = dict(kind='exception_conversion', evidence_id=key, exception=caught,
                              basis=f'{caught} → {call[1] if call and call[1] else kind}')
            if code:
                conversion['code'] = code
            extras.append(conversion)
        if not code or 'last' not in method:
            gap(key)
            continue
        if kind == 'return':
            returns.append((code, key))
            continue
        name = method['name']
        label = f'{owner}#{name}'
        identifier = f"{file}:{label}@{method['offset']}"
        matches = [s for s in by_method[file, label] if s['range'][0] <= line <= s['range'][1]]
        symbol = next((s for s in matches if s['id'] == identifier), None)
        if not symbol and len(matches) == 1 and not re.search(r'@\d+$', matches[0]['id']):
            symbol = matches[0]
        if not symbol:
            symbol = dict(kind='symbol', id=identifier, symbol=label, language='java',
                          symbol_kind='method', signature=name, file=file, title=name,
                          range=[method['first'], method['last']], audiences=[], summary='',
                          keywords=[], evidence_ids=[proof(file, method['first'], method['offset'], 'method')])
            entities.append(symbol)
            by_method[file, label].append(symbol)
        target = error(code, key, symbol)
        relation = dict(kind='raises', source=dict(kind='symbol', id=symbol['id']),
                        target=dict(kind='error_code', id=target), evidence_ids=[key])
        if relation not in prior_relations:
            snapshot['relations'].append(relation)
        extras.append(dict(kind='throw', evidence_id=key, code=code, exception=call[1], basis=label))

    for code, key in returns:
        error(code, key)
    for file, line, pos, owner, name, code in fields:
        # A generic uppercase setting is not enough to identify a standalone error.
        if code not in errors and not re.search(r'ERROR|ERR_|CODE|FAIL|FAULT', name) and not re.search(
                r'^(?:ERR[_.-]|E[0-9]|[A-Z]+[_.-][0-9])', code):
            continue
        key = proof(file, line, pos, 'definition')
        error(code, key)
        extras.append(dict(kind='definition', evidence_id=key, basis=f'{owner}.{name}', code=code))
    return extras
