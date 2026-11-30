"""Java source model and abstract values shared by the extractor."""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from tempfile import TemporaryDirectory

Field = tuple[str | None, ...]


def _source_invocation(
    root: Path, sources: list[str], *, classpath: Sequence[str] = (), sourcepath: Sequence[str] = (),
) -> tuple[list[str], list[str]]:
    root = root.resolve(strict=True)
    if not sources or not isinstance(sources, list):
        raise ValueError("sources 必須列出儲存庫內的 Java 原始碼路徑")
    files = set()
    for source in sources:
        path = (root / source).resolve(strict=True)
        if Path(source).is_absolute() or not path.is_relative_to(root):
            raise ValueError("sources 必須使用儲存庫內的相對路徑")
        for file in path.rglob("*.java") if path.is_dir() else [path]:
            resolved = file.resolve(strict=True)
            if not resolved.is_relative_to(root) or resolved.suffix != ".java" or not resolved.is_file():
                raise ValueError("sources 只能包含儲存庫內的 .java 檔案")
            files.add(str(resolved))
    if not files:
        raise ValueError("sources 找不到 Java 原始碼")

    bridge = Path(__file__).with_name("java") / "SourceModel.java"
    class_search = os.pathsep.join(str((root / path).resolve(strict=True)) for path in classpath) or "."
    source_search = os.pathsep.join(str((root / path).resolve(strict=True)) for path in sourcepath) or "."
    source_files = sorted(files)
    command = ["java", "--source", "17", str(bridge.resolve()), str(root), class_search, source_search,
               *source_files]
    return command, [Path(file).relative_to(root).as_posix() for file in source_files]


def read_sources(root: Path, sources: list[str], *, classpath: Sequence[str] = (), sourcepath: Sequence[str] = ()) -> dict:
    command, files = _source_invocation(root, sources, classpath=classpath, sourcepath=sourcepath)
    with TemporaryDirectory(prefix="bloodhound-java-") as scratch:
        run = subprocess.run(
            command,
            cwd=scratch, capture_output=True, text=True, encoding="utf-8", check=False,
        )
    if run.returncode:
        raise ValueError(f"JDK 無法讀取 Java 語法樹\n{run.stderr.strip()}")
    model = json.loads(run.stdout)
    model["files"] = files
    return model


@dataclass(frozen=True)
class Location:
    file: str
    line: int
    column: int
    symbol: str | None = None

    @property
    def key(self) -> str:
        return f"{self.file}:{self.line}:{self.column}"

    def evidence(self, **parameters) -> dict:
        evidence = {
            "file": self.file, "line": self.line,
            "method": "java-ast", "parameters": {"column": self.column, **parameters},
        }
        if self.symbol is not None:
            evidence["symbol"] = self.symbol
        return evidence


@dataclass(frozen=True)
class Flow:
    operation: str
    direction: str
    path: Field
    site: str | None = None
    transformation: Location | None = None


@dataclass(frozen=True)
class Reference:
    flow: Flow
    type_name: str | None = None
    opaque: bool = False
    type_arguments: tuple[JavaType, ...] = ()


@dataclass(frozen=True)
class Scalar:
    flows: tuple[Flow, ...] = ()


@dataclass(frozen=True)
class Hole:
    flows: tuple[Flow, ...]


@dataclass(frozen=True)
class JavaType:
    name: str
    arguments: tuple[JavaType, ...] = ()
    variable: bool = False

    def substitute(self, bindings: dict[str, JavaType]) -> JavaType:
        if self.variable:
            return bindings.get(self.name, JavaType("java.lang.Object"))
        return replace(self, arguments=tuple(arg.substitute(bindings) for arg in self.arguments))


@dataclass(frozen=True)
class TypeToken:
    target: JavaType


@dataclass(frozen=True)
class InstanceType:
    name: str


@dataclass(frozen=True)
class OptionalValue:
    present: tuple[Value, ...]
    maybe_empty: bool


@dataclass(frozen=True)
class Text:
    parts: tuple[str | Hole, ...]
    location: Location | None = None


@dataclass(frozen=True)
class Object:
    # Each member keeps both the Java accessor and its wire name.
    members: tuple[tuple[str, str, tuple[Value, ...]], ...]


@dataclass(frozen=True)
class Builder:
    key: int


@dataclass(frozen=True)
class Bean:
    key: int
    type_name: str
    building: bool = False


class Unresolved(Enum):
    VALUE = 0


UNKNOWN = Unresolved.VALUE
Value = (str | int | float | bool | None | Reference | Scalar | Text | Object | Builder | Bean | JavaType
         | TypeToken | InstanceType | OptionalValue | Unresolved)
Values = tuple[Value, ...]


def text_parts(value: Value) -> tuple[str | Hole, ...] | None:
    if isinstance(value, Text):
        return value.parts
    if isinstance(value, Reference):
        return (Hole((value.flow,)),) if value.flow.path else None
    if isinstance(value, Scalar):
        return (Hole(value.flows),)
    if value is None:
        return ("null",)
    if isinstance(value, bool):
        return ("true" if value else "false",)
    if isinstance(value, (str, int, float)):
        return (str(value),)
    return None


def literal_string(value: Value) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, Text) and all(isinstance(part, str) for part in value.parts):
        return "".join(value.parts)
    return None


def join_text(parts, location: Location) -> Text:
    joined: list[str | Hole] = []
    for part in parts:
        if isinstance(part, str):
            if joined and isinstance(joined[-1], str):
                joined[-1] += part
            elif part:
                joined.append(part)
        else:
            joined.append(part)
    return Text(tuple(joined), location)


def format_text(template: str, arguments: tuple[Value, ...], location: Location) -> Text | None:
    parts = []
    index = 0
    next_argument = 0
    previous_argument = None
    pattern = r"%(?:(\d+)\$)?(<)?([tT]?)([A-Za-z%])"
    for match in re.finditer(pattern, template):
        literal = template[index:match.start()]
        if "%" in literal:
            return None
        parts.append(literal)
        index = match.end()
        if match[0] == "%%":
            parts.append("%")
            continue
        explicit, reuse, date, conversion = match.groups()
        if reuse and (explicit or previous_argument is None):
            return None
        if explicit:
            if len(explicit) > 9:
                return None
            argument = int(explicit) - 1
        elif reuse:
            argument = previous_argument
        else:
            argument = next_argument
            next_argument += 1
        if argument < 0 or argument >= len(arguments):
            return None
        previous_argument = argument
        value = arguments[argument]
        if date and conversion in "HIklMSLNpzZsQBbhAaCYyjmdeRTrDFc":
            if isinstance(value, (str, bool, float, Object, Bean, Builder, JavaType, OptionalValue)):
                return None
            if isinstance(value, Reference) and (not value.flow.path or value.type_name == "java.lang.String"):
                return None
            flows = tuple(replace(flow, transformation=location) for flow in dependencies(value))
            parts.append(Hole(flows))
        elif not date and conversion == "s":
            value_parts = text_parts(value)
            if value_parts is None:
                return None
            parts.extend(value_parts)
        else:
            return None
    if "%" in template[index:]:
        return None
    parts.append(template[index:])
    return join_text(parts, location)


def message_format_text(template: str, arguments: tuple[Value, ...], location: Location) -> Text | None:
    """Read MessageFormat's quoted text and unstyled, numbered arguments."""
    parts = []
    quoted = False
    index = 0
    while index < len(template):
        char = template[index]
        index += 1
        if char == "'":
            if index < len(template) and template[index] == "'":
                parts.append("'")
                index += 1
            else:
                quoted = not quoted
        elif char == "{" and not quoted:
            placeholder = re.match(r"([0-9]+)\}", template[index:])
            if not placeholder or len(placeholder[1]) > 9:
                return None
            number = int(placeholder[1])
            if number >= len(arguments):
                return None
            value = text_parts(arguments[number])
            if value is None:
                return None
            parts.extend(value)
            index += placeholder.end()
        else:
            parts.append(char)
    return join_text(parts, location)


def dependencies(value: Value) -> tuple[Flow, ...]:
    if isinstance(value, Reference):
        return (value.flow,)
    if isinstance(value, Scalar):
        return value.flows
    if isinstance(value, Text):
        flows = [flow for part in value.parts if isinstance(part, Hole) for flow in part.flows]
        if len(value.parts) > 1:
            return tuple(replace(flow, transformation=value.location) for flow in flows)
        return tuple(flows)
    return ()


def _split(parts: tuple[str | Hole, ...], separator: str, limit: int = -1) -> list[tuple[str | Hole, ...]]:
    groups: list[list[str | Hole]] = [[]]
    for part in parts:
        if isinstance(part, Hole):
            groups[-1].append(part)
            continue
        first, *rest = part.split(separator, limit)
        if first:
            groups[-1].append(first)
        for item in rest:
            groups.append([item] if item else [])
        if limit != -1:
            limit -= len(rest)
    return [tuple(group) for group in groups]


def route_matches(route: str, parts: tuple[str | Hole, ...]) -> dict[Field, tuple[str | Hole, ...]] | None:
    segments = _split(parts, "/")
    template = route.split("/")
    if len(segments) != len(template):
        return None
    bindings = {}
    for segment, expected in zip(segments, template):
        match = _match_segment(expected, segment)
        if match is None or bindings.keys() & match.keys():
            return None
        bindings.update(match)
    return bindings


def _match_segment(expected: str, segment: tuple[str | Hole, ...]) -> dict | None:
    names = re.findall(r"\{([^{}]+)\}", expected)
    if not names:
        return {} if segment == ((expected,) if expected else ()) else None
    literals = re.split(r"\{[^{}]+\}", expected)
    # Consecutive parameters have no boundary from which to recover their values.
    if len(set(names)) != len(names) or any(not part for part in literals[1:-1]) or "\0" in expected:
        return None
    pattern = "(.+?)".join(re.escape(literal) for literal in literals)
    text = "".join(part if isinstance(part, str) else "\0" for part in segment)
    match = re.fullmatch(pattern, text)
    if not match:
        return None
    holes = iter(part for part in segment if isinstance(part, Hole))
    bindings = {}
    for name, group in zip(names, match.groups()):
        pieces = re.split(r"(\x00)", group)
        bindings[("path", name)] = tuple(next(holes) if part == "\0" else part for part in pieces if part)
    return bindings


def split_url(parts: tuple[str | Hole, ...]) -> tuple[tuple[str | Hole, ...], dict | None]:
    path, *query = _split(parts, "?", 1)
    if any(isinstance(part, str) and ("#" in part or "\0" in part or any(char.isspace() for char in part)) for part in path):
        return (), None
    parameters = {}
    if query:
        for pair in _split(query[0], "&"):
            key, *value = _split(pair, "=", 1)
            if (len(key) != 1 or not isinstance(key[0], str) or not key[0]
                    or any(char in key[0] for char in "#%+") or ("query", key[0]) in parameters):
                return path, None
            if value and any(isinstance(part, str) and "#" in part for part in value[0]):
                return path, None
            parameters[("query", key[0])] = value[0] if value else ()
    return path, parameters
