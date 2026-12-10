"""Extract Dogstack evidence from configured Java entrypoints."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from itertools import product
from pathlib import Path

from ._java import (
    UNKNOWN, Bean, Builder, Field, Flow, InstanceType, JavaType, Location, Object, OptionalValue, Reference, Scalar,
    Text, TypeToken, Value, Values,
    dependencies, format_text, join_text, literal_string, message_format_text, read_sources, route_matches,
    split_url, text_parts,
)
from ._java_config import java_config, validate_java_bindings
from .snapshot import build_snapshot, field_path

_MAX_BRANCHES = 32
_MAX_HELPERS = 12
_BUILDERS = {"java.lang.StringBuilder", "java.lang.StringBuffer"}
_SCALAR_TYPES = {"java.lang.String", "boolean", "byte", "short", "int", "long", "char", "float", "double"}
_STRING_TRANSFORMS = {"trim", "strip", "toLowerCase", "toUpperCase", "replace", "substring"}
_LOGGERS = {"java.util.logging.Logger", "org.slf4j.Logger", "org.apache.logging.log4j.Logger", "org.apache.commons.logging.Log"}
_LOG_LEVELS = {"trace", "debug", "info", "warn", "warning", "error", "fatal", "log", "fine", "finer", "finest", "severe"}
_LOG_CHECKS = {"isTraceEnabled", "isDebugEnabled", "isInfoEnabled", "isWarnEnabled", "isErrorEnabled", "isLoggable"}
_TYPE_TOKENS = {"com.google.gson.reflect.TypeToken", "com.fasterxml.jackson.core.type.TypeReference"}
_DECODERS = {
    ("com.google.gson.Gson", "fromJson"),
    ("com.fasterxml.jackson.databind.ObjectMapper", "readValue"),
    ("com.alibaba.fastjson.JSON", "parseObject"),
    ("com.alibaba.fastjson2.JSON", "parseObject"),
}


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _endpoint(operation: str, direction: str | None = None, path: Field = ()) -> dict:
    if path:
        return {"operation": operation, "direction": direction, "path": list(path)}
    return {"operation": operation}


def _unique(values: Iterable[Value]) -> Values:
    return tuple(dict.fromkeys(values))


def _java_type(node: dict) -> JavaType:
    return JavaType(node["name"], tuple(_java_type(arg) for arg in node["arguments"]), node.get("variable", False))


@dataclass
class Frame:
    symbol: str
    stack: tuple[str, ...]
    call_chain: tuple[str, ...] = ()
    values: dict[str, Values] = field(default_factory=dict)
    builders: dict[int, Text] = field(default_factory=dict)
    beans: dict[int, dict[str, tuple[Values, Location]]] = field(default_factory=dict)
    this: Value = UNKNOWN

    def location(self, node: dict) -> Location:
        return Location(**node["point"], symbol=self.symbol)

    def fork(self) -> Frame:
        return replace(self, values=self.values.copy(), builders=self.builders.copy(),
                       beans={key: members.copy() for key, members in self.beans.items()})


@dataclass
class Call:
    target: str
    site: str
    location: Location
    response: str
    response_methods: dict[str, dict]
    requests: list[dict[Field, Text] | None] = field(default_factory=list)


@dataclass
class Return:
    values: Values
    location: Location
    frame: Frame


class UnresolvedBranch(Exception):
    """A branch stopped after recording why subsequent data flow is uncertain."""


class Extraction:
    def __init__(self, model: dict, operations: list[dict], clients: dict, java: dict):
        self.model = model
        self.operations = {op["id"]: op for op in operations}
        self.clients = clients
        self.client_types = {signature.partition("#")[0] for signature in clients}
        self.java = java
        self.type_tokens = _TYPE_TOKENS | set(java.get("type_tokens", []))
        self.touched: set[str] = set()
        self.relations: dict[str, dict] = {}
        self.gaps: dict[str, dict] = {}
        self.calls: dict[tuple[str, str], Call] = {}
        self.operation = ""
        self.next_builder = 0
        self.next_bean = 0
        self.diagnosed_files: set[str] = set()
        self.locations: dict[str, Location] = {}
        self.field_sources: dict[tuple, list[tuple[str, Location]]] = {}

    def endpoint(self, operation: str, direction: str | None = None, path: Field = ()) -> dict:
        self.touched.add(operation)
        if path:
            fields = self.operations[operation]["inputs" if direction == "input" else "outputs"]
            if list(path) not in fields:
                fields.append(list(path))
        return _endpoint(operation, direction, path)

    def relation(self, kind: str, source: dict, target: dict, location: Location, *,
                 aliases: list | None = None, **parameters) -> None:
        evidence = location.evidence(**parameters)
        if aliases:
            evidence["aliases"] = aliases
        relation = {"kind": kind, "source": source, "target": target, "evidence": evidence}
        self.relations[_canonical(relation)] = relation

    def gap(self, kind: str, reason: str, location: Location, flow: Flow | None = None, **parameters) -> None:
        scope = self.endpoint(flow.operation, flow.direction, flow.path) if flow else self.endpoint(self.operation)
        if flow and flow.site:
            parameters["call_site"] = flow.site
        gap = {"kind": kind, "reason": reason, "scope": scope, "evidence": location.evidence(**parameters)}
        self.gaps[_canonical(gap)] = gap

    def stop(self, kind: str, reason: str, node: dict, frame: Frame) -> None:
        self.gap(kind, reason, frame.location(node), **self.invocation_details(node))
        raise UnresolvedBranch

    @staticmethod
    def invocation_details(node: dict) -> dict:
        if node["kind"] not in {"NEW_CLASS", "METHOD_INVOCATION"}:
            return {}
        receiver = node.get("receiver", {})
        owner = node.get("owner") or receiver.get("type") or receiver.get("type_hint") or node.get("owner_hint")
        details = {"kind": node["kind"], "arguments": len(node["args"])}
        for key, value in (("owner", owner), ("method", node.get("method")), ("signature", node.get("signature"))):
            if value:
                details[key] = value
        return {"java_call": details}

    def handler(self, operation: str, binding: dict, fallback_file: str) -> None:
        self.operation = operation
        self.touched.add(operation)
        self.calls = {}
        self.diagnosed_files.clear()
        symbol = binding["method"]
        method = self.model["methods"].get(symbol)
        if method is None:
            self.locations[operation] = Location(fallback_file, 1, 1, symbol)
            self.gap("missing_handler", "找不到設定指定的 Java 方法本體", self.locations[operation])
            return
        self.locations[operation] = Location(**method["point"], symbol=symbol)
        frame = Frame(symbol, (symbol,))
        parameter_paths = binding.get("parameters", {})
        parameter_names = {parameter["name"] for parameter in method["parameters"]}
        if parameter_paths.keys() - parameter_names:
            raise ValueError(f"{symbol} 的 parameters 含未宣告的 Java 參數")
        for parameter in method["parameters"]:
            path = parameter_paths.get(parameter["name"])
            value: Value = UNKNOWN
            if path:
                self.endpoint(operation, "input", tuple(path))
                value = Reference(Flow(operation, "input", tuple(path)), parameter.get("type"))
                self.record_type("input", tuple(path), parameter.get("type"), frame.location(parameter))
            elif parameter.get("type") in _SCALAR_TYPES:
                value = Scalar()
            frame.values[parameter["key"]] = (value,)

        for result in self.run_method(method, frame):
            for value in result.values:
                self.return_value(value, (), result.location, result.frame)
        for call in self.calls.values():
            self.finish_call(call)

    def run_method(self, method: dict, frame: Frame) -> list[Return]:
        file = method["point"]["file"]
        if file not in self.diagnosed_files:
            self.diagnosed_files.add(file)
            for error in self.model["errors"]:
                if error["file"] in (None, file):
                    self.gap("java_diagnostic", f"Java 型別或語法無法完整辨識（{error['code']}）",
                             Location(file, error["line"], 1))
        returned: list[Return] = []
        remaining = self.statement(method["body"], frame, returned)
        for branch in remaining:
            returned.append(Return((UNKNOWN,), frame.location(method["body"]), branch))
        return returned

    def statement(self, node: dict | None, frame: Frame, returned: list[Return]) -> list[Frame]:
        if node is None:
            return [frame]
        try:
            kind = node["kind"]
            if kind == "BLOCK":
                frames = [frame]
                for child in node["statements"]:
                    frames = [later for current in frames for later in self.statement(child, current, returned)]
                    if len(frames) > _MAX_BRANCHES:
                        self.stop("extraction_limit", "Java 分支超過擷取上限", child, frame)
                return frames
            if kind == "IF":
                choices = self.condition(node["test"], frame)
                return [later for choice in choices
                        for later in self.statement(node["yes" if choice else "no"], frame.fork(), returned)]
            if kind == "RETURN":
                returned.append(Return(self.evaluate(node["value"], frame), frame.location(node), frame))
                return []
            if kind == "THROW":
                self.evaluate(node["value"], frame)
                return []
            if kind == "TRY":
                return self.try_statement(node, frame, returned)
            if kind == "ENHANCED_FOR_LOOP":
                return self.inspect_iteration(node, frame, returned)
            if kind == "VARIABLE":
                frame.values[node["key"]] = self.evaluate(node["value"], frame)
            elif kind == "EXPRESSION_STATEMENT":
                self.evaluate(node["value"], frame)
            elif kind != "EMPTY_STATEMENT":
                self.stop("unsupported_statement", f"尚無法追蹤 Java 敘述 {kind}", node, frame)
            return [frame]
        except UnresolvedBranch:
            return []

    def try_statement(self, node: dict, frame: Frame, returned: list[Return]) -> list[Frame]:
        body_frame = frame.fork()
        pending: list[Return] = []
        if node["resources"]:
            self.gap("try_resource_cleanup", "資源關閉與例外行為需要額外證據", frame.location(node))
            for resource in node["resources"]:
                if resource["kind"] == "VARIABLE":
                    self.statement(resource, body_frame, pending)
        normal = self.statement(node["body"], body_frame, pending)
        possible_writes = [*normal, *(result.frame for result in pending)]
        continuing = list(normal)
        for clause in node["catches"]:
            fallback = frame.fork()
            for key, initial in frame.values.items():
                alternatives = _unique((*initial, *(value for branch in possible_writes
                                                     for value in branch.values.get(key, ()))))
                if any(isinstance(value, (Bean, Builder)) for value in alternatives):
                    if any(branch.beans != frame.beans or branch.builders != frame.builders for branch in possible_writes):
                        self.gap("exceptional_mutation", "例外路徑中的可變物件狀態待確認", frame.location(clause))
                    continue
                fallback.values[key] = alternatives
            fallback.values[clause["parameter"]["key"]] = (UNKNOWN,)
            continuing.extend(self.statement(clause["body"], fallback, pending))
        if not node["finally"]:
            returned.extend(pending)
            return continuing
        for result in pending:
            for final_frame in self.statement(node["finally"], result.frame, returned):
                returned.append(replace(result, frame=final_frame))
        return [branch for before in continuing for branch in self.statement(node["finally"], before, returned)]

    def inspect_iteration(self, node: dict, frame: Frame, returned: list[Return]) -> list[Frame]:
        values = self.evaluate(node["iterable"], frame)
        parameter = node["parameter"]
        self.gap("iteration_limit", "只追蹤零次與單次迭代，後續迭代的影響待確認", frame.location(node))
        each: Values = tuple(Reference(replace(value.flow, path=(*value.flow.path, None)), parameter.get("type"))
                             if isinstance(value, Reference) and not value.opaque else UNKNOWN for value in values)
        entered = frame.fork()
        entered.values[parameter["key"]] = self.scalar_arguments(parameter, each)
        return [frame, *self.statement(node["body"], entered, returned)]

    def condition(self, node: dict, frame: Frame) -> tuple[bool, ...]:
        while node["kind"] == "PARENTHESIZED":
            node = node["value"]
        values = self.evaluate(node, frame)
        presence = node["kind"] in {"EQUAL_TO", "NOT_EQUAL_TO"} and any(
            node[side]["kind"] == "NULL_LITERAL" for side in ("left", "right")
        )
        choices = []
        for value in values:
            choices.extend((value,) if type(value) is bool else (True, False))
            for flow in dependencies(value):
                if not flow.path:
                    self.gap("unresolved_control", "整包值參與分支，無法確認個別欄位的行為", frame.location(node), flow)
                    continue
                self.use("validate", flow, frame.location(node), behavior="presence_check" if presence else "branch")
        return tuple(dict.fromkeys(choices))

    def evaluate(self, node: dict | None, frame: Frame) -> Values:
        if node is None:
            return (UNKNOWN,)
        kind = node["kind"]
        if "literal" in node:
            return (node["literal"],)
        if "class_literal" in node:
            return (JavaType(node["class_literal"]),)
        if kind in {"IDENTIFIER", "MEMBER_SELECT"}:
            if node.get("name") == "this":
                return (frame.this,)
            field = self.model["beans"].get(node.get("field_owner"), {}).get("fields", {}).get(node.get("name"))
            if field:
                receivers = self.evaluate(node["receiver"], frame) if "receiver" in node else (frame.this,)
                return _unique(value for receiver in receivers
                               for value in self.read_field(receiver, field, frame.location(node), frame))
            return frame.values.get(node.get("key"), (UNKNOWN,))
        if kind == "PARENTHESIZED":
            return self.evaluate(node["value"], frame)
        if kind == "TYPE_CAST":
            values = self.evaluate(node["value"], frame)
            type_name = node.get("type") or node.get("type_hint")
            return tuple(replace(value, type_name=type_name, type_arguments=())
                         if isinstance(value, Reference) and type_name not in (None, "java.lang.Object", value.type_name) else value
                         for value in values)
        if kind in {"ASSIGNMENT", "PLUS_ASSIGNMENT"}:
            key = node["key"]
            if not node["local"] or key not in frame.values:
                if kind == "ASSIGNMENT":
                    target = node["target"]
                    field = self.model["beans"].get(target.get("field_owner"), {}).get("fields", {}).get(target.get("name"))
                    receivers = self.evaluate(target["receiver"], frame) if "receiver" in target else (frame.this,)
                    if field and len(receivers) == 1 and isinstance(receivers[0], Bean):
                        values = self.evaluate(node["value"], frame)
                        self.write_field(receivers[0], field, values, frame.location(node), frame)
                        return values
                self.stop("unsupported_mutation", "變更了未能追蹤的 Java 值", node, frame)
            right = self.evaluate(node["value"], frame)
            if kind == "PLUS_ASSIGNMENT":
                right = self.binary("PLUS", frame.values[key], right, node, frame)
            frame.values[key] = right
            return right
        if kind == "CONDITIONAL_EXPRESSION":
            results = []
            for choice in self.condition(node["test"], frame):
                branch = frame.fork()
                try:
                    results.extend(self.evaluate(node["yes" if choice else "no"], branch))
                except UnresolvedBranch:
                    results.append(UNKNOWN)
                if (branch.values != frame.values or branch.builders != frame.builders
                        or any(branch.beans.get(key) != value for key, value in frame.beans.items())):
                    self.stop("unsupported_mutation", "無法合併三元運算式中的可變狀態", node, frame)
                frame.beans.update(branch.beans)
            return _unique(results)
        if kind == "NEW_CLASS":
            return self.construct(node, frame)
        if kind == "METHOD_INVOCATION":
            return self.invoke(node, frame)
        if kind in {"CONDITIONAL_AND", "CONDITIONAL_OR"}:
            return self.logical(node, frame)
        if kind in {"LAMBDA_EXPRESSION", "MEMBER_REFERENCE"}:
            self.gap("unresolved_function", "尚無呼叫端證據可確認 Java 函式值何時執行", frame.location(node))
            return (UNKNOWN,)
        if kind in {"PLUS", "MINUS", "MULTIPLY", "DIVIDE", "REMAINDER", "EQUAL_TO", "NOT_EQUAL_TO",
                    "GREATER_THAN", "GREATER_THAN_EQUAL", "LESS_THAN", "LESS_THAN_EQUAL"}:
            left = self.evaluate(node["left"], frame)
            right = self.evaluate(node["right"], frame)
            if kind == "PLUS" and node.get("type") == "java.lang.String":
                left = self.scalar_arguments(node["left"], left)
                right = self.scalar_arguments(node["right"], right)
            return self.binary(kind, left, right, node, frame)
        if kind == "LOGICAL_COMPLEMENT":
            values = self.evaluate(node["value"], frame)
            return _unique(not value if type(value) is bool else value for value in values)
        self.stop("unsupported_expression", f"尚無法追蹤 Java 運算式 {kind}", node, frame)

    def combinations(self, values: list[Values], node: dict, frame: Frame):
        count = 1
        for alternatives in values:
            count *= len(alternatives)
            if count > _MAX_BRANCHES:
                self.stop("extraction_limit", "Java 運算式的候選值超過擷取上限", node, frame)
        return product(*values)

    def logical(self, node: dict, frame: Frame) -> Values:
        left = self.evaluate(node["left"], frame)
        short_value = node["kind"] == "CONDITIONAL_OR"
        if all(value is short_value for value in left):
            return (short_value,)
        if all(type(value) is bool and value is not short_value for value in left):
            return self.evaluate(node["right"], frame)
        branch = frame.fork()
        try:
            right = self.evaluate(node["right"], branch)
        except UnresolvedBranch:
            right = (UNKNOWN,)
        if branch.values != frame.values or branch.builders != frame.builders or branch.beans != frame.beans:
            self.stop("conditional_mutation", "無法合併短路運算式中的可變狀態", node, frame)
        location = frame.location(node)
        values = []
        for first, second in self.combinations([left, right], node, frame):
            if first is short_value:
                values.append(short_value)
            elif type(first) is bool:
                values.append(second)
            elif second is short_value:
                values.append(short_value)
            else:
                values.append(self.derived((first, second), location))
        return _unique(values)

    def binary(self, kind: str, left: Values, right: Values, node: dict, frame: Frame) -> Values:
        location = frame.location(node)
        results = []
        for first, second in self.combinations([left, right], node, frame):
            if kind == "PLUS" and node.get("type") == "java.lang.String":
                a, b = text_parts(first), text_parts(second)
                results.append(join_text((*a, *b), location) if a is not None and b is not None else UNKNOWN)
            elif kind in {"EQUAL_TO", "NOT_EQUAL_TO"} and (first is None or second is None):
                other = second if first is None else first
                if other is None or isinstance(other, (str, bool, int, float, Object, Builder, Text)):
                    results.append((first is second) == (kind == "EQUAL_TO"))
                else:
                    results.append(self.derived((first, second), location))
            elif type(first) in (int, float, bool) and type(second) in (int, float, bool):
                comparisons = {
                    "EQUAL_TO": first == second, "NOT_EQUAL_TO": first != second,
                    "GREATER_THAN": first > second, "GREATER_THAN_EQUAL": first >= second,
                    "LESS_THAN": first < second, "LESS_THAN_EQUAL": first <= second,
                }
                results.append(comparisons.get(kind, Scalar()))
            else:
                results.append(self.derived((first, second), location))
        return _unique(results)

    @staticmethod
    def derived(values: tuple[Value, ...], location: Location) -> Value:
        flows = tuple(dict.fromkeys(
            replace(flow, transformation=location) for value in values for flow in dependencies(value)
        ))
        if not flows and UNKNOWN in values:
            return UNKNOWN
        return Scalar(flows)

    def construct(self, node: dict, frame: Frame) -> Values:
        owner = node.get("owner") or node.get("type") or node.get("owner_hint")
        signature = node.get("signature")
        args = [self.evaluate(child, frame) for child in node["args"]]
        location = frame.location(node)
        declared = _java_type(node["construction_type"])
        if declared.name in self.type_tokens and len(declared.arguments) == 1 and not args and not node.get("custom_body"):
            return (TypeToken(declared.arguments[0]),)
        if owner not in self.model["beans"] and declared.name in self.model["beans"]:
            owner = declared.name
        if not node["anonymous"] and owner in _BUILDERS and len(args) <= 1:
            initial: tuple = ()
            if args and signature not in {f"{owner}#<init>(int)"}:
                initial = text_parts(args[0][0]) if len(args[0]) == 1 else None
            if initial is None:
                self.stop("unresolved_builder", "無法辨識字串建構器的初始值", node, frame)
            self.next_builder += 1
            builder = Builder(self.next_builder)
            frame.builders[builder.key] = join_text(initial, location)
            return (builder,)
        components = self.model["records"].get(owner)
        canonical = f"{owner}#<init>({','.join(component['type'] for component in components or [])})"
        if components is not None and signature == canonical and signature not in self.model["methods"]:
            members = []
            for component, values in zip(components, args):
                name, wire = component["name"], component["wire"]
                members.append((name, wire, values))
                for value in values:
                    # Keeping the constructor site makes the Java alias independently reviewable.
                    for flow in dependencies(value):
                        if flow.path and flow.path != (name,):
                            self.use("read", flow, location, behavior="dto_alias",
                                     aliases=[{"path": list(flow.path), "alias": [name]}])
            return (Object(tuple(members)),)
        if not node["anonymous"] and owner in self.model["beans"]:
            bean = self.new_bean(owner, frame)
            if signature in self.model["methods"]:
                self.helper(signature, node, frame, (bean,), args)
                return (bean,)
            if not args:
                return (bean,)
        if owner in self.client_types and not any(flow.site for values in args for value in values for flow in dependencies(value)):
            self.gap("unresolved_constructor", "無法驗證客戶端建構式的執行條件", location, **self.invocation_details(node))
            return (InstanceType(owner),)
        self.opaque_invocation("unresolved_constructor", "無法驗證建構式是否保留輸入值", node, frame, args)
        return (InstanceType(declared.name),) if "." in declared.name else (UNKNOWN,)

    def invoke(self, node: dict, frame: Frame) -> Values:
        owner, method, signature = node.get("owner"), node.get("method"), node.get("signature")
        receiver = self.evaluate(node["receiver"], frame) if "receiver" in node else (frame.this,)
        optional = self.optional_call(node, frame, receiver)
        if optional is not None:
            return optional
        args = [self.evaluate(child, frame) for child in node["args"]]
        location = frame.location(node)
        client = self.method_binding(self.clients, node, receiver, args)
        if client is not None:
            return self.client(node, frame, client, args)
        receiver_type = self.receiver_owner(node, receiver)
        if method == "getType" and not args and receiver and all(isinstance(value, TypeToken) for value in receiver):
            return _unique(value.target for value in receiver)
        if (receiver_type, method) in _DECODERS and len(args) == 2:
            return self.decode(node, frame, args, location)
        if receiver_type == "org.springframework.http.ResponseEntity":
            if method == "ok" and len(args) == 1:
                return args[0]
            if method in {"status", "ok", "badRequest", "notFound", "noContent"}:
                return (InstanceType("org.springframework.http.ResponseEntity.BodyBuilder"),)
        if receiver_type == "org.springframework.http.ResponseEntity.BodyBuilder" and method == "body" and len(args) == 1:
            return args[0]
        accessor = self.method_binding(self.java.get("accessors", {}), node, receiver, args)
        if accessor is not None:
            return self.mapped_accessor(accessor, node, receiver, location)
        transport = self.transport_accessor(node, frame, receiver, args, location)
        if transport is not None:
            return transport
        passthrough = self.method_binding(self.java.get("passthrough", {}), node, receiver, args)
        if passthrough is not None:
            member = passthrough["input"]
            if member == "receiver":
                return receiver
            if member < len(args):
                return args[member]
            self.stop("invalid_passthrough", "轉傳設定的參數位置與呼叫點不符", node, frame)
        wrapper = self.method_binding(self.java.get("wrappers", {}), node, receiver, args)
        if wrapper is not None:
            index = wrapper["argument"]
            if index >= len(args):
                self.stop("invalid_wrapper", "回應包裝設定的參數位置與呼叫點不符", node, frame)
            values = args[index]
            for name in reversed(wrapper["path"]):
                values = (Object(((name, name, values),)),)
            return values
        bean_result = self.bean_call(node, frame, receiver, args)
        if bean_result is not None:
            return bean_result
        if owner == "java.util.Map" and method == "of":
            members = []
            for names, values in zip(args[::2], args[1::2]):
                key = literal_string(names[0]) if len(names) == 1 else None
                if key is None or any(key == name for name, _, _ in members):
                    self.stop("dynamic_projection", "輸出的 JSON 鍵值無法靜態確認", node, frame)
                members.append((key, key, values))
            return (Object(tuple(members)),)
        if owner == "java.util.Map" and method in {"get", "containsKey"}:
            return self.map_access(receiver, args[0], node, frame)
        if owner in _BUILDERS or any(isinstance(value, Builder) for value in receiver):
            return self.builder_call(receiver, args, node, frame)
        if method == "format" and owner in {"java.lang.String", "java.text.MessageFormat"} and args:
            texts = []
            offset = int(signature.startswith("java.lang.String#format(java.util.Locale,"))
            operands = args[offset:]
            operands = [operands[0], *[self.scalar_arguments(arg, values)
                                      for arg, values in zip(node["args"][offset + 1:], operands[1:])]]
            formatter = message_format_text if owner == "java.text.MessageFormat" else format_text
            for template, *arguments in self.combinations(operands, node, frame):
                literal = literal_string(template)
                formatted = formatter(literal, tuple(arguments), location) if literal is not None else None
                if formatted is None:
                    self.gap("unresolved_format", "無法靜態解析 Java 字串格式或參數", location,
                             template_known=literal is not None, unresolved_arguments=arguments.count(UNKNOWN),
                             **self.invocation_details(node))
                    raise UnresolvedBranch
                texts.append(formatted)
            return _unique(texts)
        if owner == "java.net.URLEncoder" and method == "encode" and args:
            return self.transform(args, node, frame)
        if owner == "java.lang.String" and method in _STRING_TRANSFORMS:
            return self.transform([receiver, *args], node, frame)
        if owner == "java.lang.String" and method == "concat" and len(args) == 1:
            return self.binary("PLUS", receiver, args[0], node, frame)
        if method == "valueOf" and owner in self.model["enums"] and len(args) == 1:
            for value in args[0]:
                for flow in dependencies(value):
                    if flow.path and flow.transformation is None:
                        self.use("deserialize", flow, location, behavior="strict_enum",
                                 enum_values=self.model["enums"][owner], exception="java.lang.IllegalArgumentException")
            return _unique(self.derived((value,), location) for value in args[0])
        if self.logging_call(node, frame, signature):
            for values in args:
                for value in values:
                    if isinstance(value, Reference) and not value.flow.path:
                        self.gap("logging_projection", "記錄整包資料，欄位格式之影響待確認", location, value.flow)
            return (Scalar() if method in _LOG_CHECKS else UNKNOWN,)
        if method == "<init>" and frame.symbol.split("#")[-1].startswith("<init>(") and not args:
            if signature == "java.lang.Object#<init>()":
                return (UNKNOWN,)
        if signature in self.model["methods"] and node.get("fixed"):
            if owner in self.model["records"] and any(isinstance(value, (Object, Reference)) for value in receiver):
                self.stop("custom_accessor", "DTO 自訂方法的欄位映射需要額外證據", node, frame)
            return self.helper(signature, node, frame, receiver, args)
        if not args and owner in self.model["records"]:
            for component in self.model["records"][owner]:
                if method == component["name"]:
                    return _unique(value for dto in receiver
                                   for value in self.member(dto, method, component["wire"], location))
        candidates = self.model["dispatch"].get(signature, [])
        configured = self.java.get("dispatch", {}).get(signature)
        if configured is not None and configured not in candidates:
            self.stop("invalid_dispatch", "設定的實作與原始碼中的覆寫關係無法核對", node, frame)
        if configured or len(candidates) == 1:
            if not configured:
                self.gap("unverified_dispatch", "依唯一可見的實作擷取證據，實際部署繫結待確認", location)
            return self.helper(configured or candidates[0], node, frame, receiver, args)
        if candidates:
            self.stop("ambiguous_dispatch", "原始碼中有多種實作，需確認實際部署繫結", node, frame)
        if node.get("abstract") and not owner.startswith(("java.", "javax.", "jdk.")):
            self.stop("unmapped_sdk", "呼叫介面缺少可確認的實作或操作映射", node, frame)
        return self.opaque_invocation("unresolved_call", "無法確認呼叫實作、動態分派或欄位行為",
                                      node, frame, [receiver, *args])

    @staticmethod
    def scalar_arguments(node: dict, values: Values) -> Values:
        if node.get("type") in _SCALAR_TYPES:
            return tuple(Scalar() if value is UNKNOWN else value for value in values)
        return values

    def opaque_invocation(self, kind: str, reason: str, node: dict, frame: Frame, arguments: list[Values]) -> Values:
        beans = set()

        def can_mutate(value: Value) -> bool:
            if isinstance(value, Reference):
                return value.type_name not in _SCALAR_TYPES
            if isinstance(value, Object):
                return any(can_mutate(member) for _, _, values in value.members for member in values)
            if isinstance(value, OptionalValue):
                return any(can_mutate(member) for member in value.present)
            if isinstance(value, Bean) and value.key not in beans:
                beans.add(value.key)
                return any(can_mutate(member) for members, _ in frame.beans[value.key].values() for member in members)
            return isinstance(value, Builder)

        values = [value for choices in arguments for value in choices]
        self.gap(kind, reason, frame.location(node), **self.invocation_details(node))
        if any(can_mutate(value) for value in values):
            raise UnresolvedBranch
        for key in beans:
            frame.beans[key].clear()
        return (UNKNOWN,)

    def transform(self, args: list[Values], node: dict, frame: Frame) -> Values:
        location = frame.location(node)
        return _unique(self.derived(values, location) for values in self.combinations(args, node, frame))

    def optional_call(self, node: dict, frame: Frame, receiver: Values) -> Values | None:
        method = node.get("method")
        args = node["args"]
        if node.get("owner") == "java.util.Optional":
            if method == "empty" and not args:
                return (OptionalValue((), True),)
            if method in {"of", "ofNullable"} and len(args) == 1:
                values = self.evaluate(args[0], frame)
                maybe_empty = method == "ofNullable" and any(value is None or value is UNKNOWN
                                                                   or isinstance(value, (Reference, Scalar)) for value in values)
                return (OptionalValue(tuple(value for value in values if value is not None), maybe_empty),)
        if not receiver or any(not isinstance(value, OptionalValue) for value in receiver):
            return None
        present = _unique(value for optional in receiver for value in optional.present)
        maybe_empty = any(optional.maybe_empty for optional in receiver)
        if method == "get" and not args:
            return present or (UNKNOWN,)
        if method in {"isPresent", "isEmpty"} and not args:
            choices = ([True] if present else []) + ([False] if maybe_empty else [])
            return tuple(choice if method == "isPresent" else not choice for choice in choices) or (UNKNOWN,)
        if method == "orElse" and len(args) == 1:
            fallback = self.evaluate(args[0], frame)
            return _unique((*present, *fallback)) if maybe_empty else present
        if method in {"map", "filter", "flatMap", "orElseGet"} and len(args) == 1:
            function = args[0]
            if method == "orElseGet":
                return _unique((*present, *self.inline_function(function, (), frame))) if maybe_empty else present
            mapped = self.inline_function(function, (present,), frame) if present else ()
            if method == "filter":
                return (OptionalValue(present if any(value is not False for value in mapped) else (),
                                      maybe_empty or any(value is not True for value in mapped)),)
            if method == "flatMap" and all(isinstance(value, OptionalValue) for value in mapped):
                return (OptionalValue(_unique(v for optional in mapped for v in optional.present),
                                      maybe_empty or any(optional.maybe_empty for optional in mapped)),)
            if method == "map":
                return (OptionalValue(tuple(value for value in mapped if value is not None),
                                      maybe_empty or any(value is None or value is UNKNOWN or isinstance(value, Reference)
                                                         for value in mapped)),)
        return None

    def inline_function(self, node: dict, inputs: tuple[Values, ...], frame: Frame) -> Values:
        branch = frame.fork()
        if node["kind"] == "LAMBDA_EXPRESSION" and len(node["parameters"]) == len(inputs):
            branch.values.update({parameter["key"]: values for parameter, values in zip(node["parameters"], inputs)})
            body = node["body"]
            if body["kind"] == "BLOCK":
                returns: list[Return] = []
                self.statement(body, branch, returns)
                return _unique(value for returned in returns for value in returned.values
                               if not isinstance(value, (Bean, Builder))) or (UNKNOWN,)
            values = self.evaluate(body, branch)
            if branch.beans == frame.beans and branch.builders == frame.builders:
                return values
        self.gap("unresolved_function", "函式值或其狀態超出可追蹤的內嵌回呼", frame.location(node))
        return (UNKNOWN,)

    def method_binding(self, mappings: dict, node: dict, values: Values, args: list[Values]) -> dict | None:
        signature = node.get("signature")
        if signature in mappings:
            return mappings.get(signature)
        receiver = node.get("receiver", {})
        owners = {receiver.get("type_name"), receiver.get("type"), receiver.get("type_hint"), receiver.get("declared_type")}
        if "construction_type" in receiver:
            owners.add(receiver["construction_type"]["name"])
        owners.update(value.type_name for value in values if isinstance(value, (Bean, Reference)))
        owners.update(value.name for value in values if isinstance(value, InstanceType))
        method = node.get("method")
        arguments = []
        for arg, possible in zip(node["args"], args):
            type_name = arg.get("type") or arg.get("declared_type")
            if type_name is None and possible and all(isinstance(value, (str, Text)) for value in possible):
                type_name = "java.lang.String"
            if type_name is None and possible and all(isinstance(value, Reference) for value in possible):
                types = {value.type_name for value in possible}
                type_name = types.pop() if len(types) == 1 else None
            arguments.append(type_name or arg.get("type_hint"))
        if method and signature is None and all(arguments):
            found = [mappings[key] for owner in owners if owner
                     if (key := f"{owner}#{method}({','.join(arguments)})") in mappings]
            if len(found) == 1:
                return found[0]
        if method:
            if signature is not None:
                owners = {signature.partition("#")[0]}
            found = [mappings[key] for owner in owners if owner
                     if (key := f"{owner}#{method}/{len(args)}") in mappings]
            if len(found) == 1:
                return found[0]
        return None

    @staticmethod
    def receiver_owner(node: dict, values: Values) -> str | None:
        owners = {value.name for value in values if isinstance(value, InstanceType)}
        if len(owners) == 1:
            return owners.pop()
        receiver = node.get("receiver", {})
        return node.get("owner") or receiver.get("type_name") or receiver.get("type") or receiver.get("type_hint")

    def decode(self, node: dict, frame: Frame, args: list[Values], location: Location) -> Values:
        values = []
        for source, target in self.combinations(args, node, frame):
            if isinstance(source, Reference) and isinstance(target, JavaType):
                values.append(replace(source, type_name=target.name, type_arguments=target.arguments))
            else:
                values.append(UNKNOWN)
                if isinstance(source, Reference):
                    self.gap("unresolved_decode_type", "無法確認 JSON 解碼後的資料型別", location, source.flow)
        return _unique(values)

    def mapped_accessor(self, binding: dict, node: dict, receivers: Values, location: Location) -> Values:
        results = []
        path = tuple(binding["path"])
        type_name = binding.get("type") or node.get("type") or node.get("type_hint")
        for receiver in receivers:
            if not isinstance(receiver, Reference):
                results.append(UNKNOWN)
                continue
            flow = replace(receiver.flow, path=(*receiver.flow.path, *path))
            if path:
                self.use("read", flow, location, behavior="configured_accessor",
                         aliases=[{"path": list(flow.path), "alias": [node["method"]]}])
            results.append(Reference(flow, type_name, opaque=receiver.opaque and not path))
        return _unique(results)

    def transport_accessor(self, node: dict, frame: Frame, receivers: Values, arguments: list[Values],
                           location: Location) -> Values | None:
        method = node.get("method")
        if not method or not receivers:
            return None
        results = []
        resolved = False
        for value in receivers:
            if not isinstance(value, Reference):
                results.append(UNKNOWN)
                continue
            flow = value.flow
            call = self.calls.get((flow.site, flow.operation))
            binding = None
            if call and not flow.path:
                binding = call.response_methods.get(f"{method}/{len(arguments)}")
                if binding is None and not arguments:
                    binding = call.response_methods.get(method)
            if binding is None:
                results.append(UNKNOWN)
                continue
            resolved = True
            index = binding.get("type_argument")
            if index is None:
                results.extend(self.mapped_accessor(binding, node, (value,), location))
                continue
            targets = arguments[index] if index < len(arguments) else ()
            types = _unique(token.target if isinstance(token, TypeToken) else token
                            for token in targets if isinstance(token, (TypeToken, JavaType)))
            if not types or len(types) != len(targets):
                self.gap("unresolved_decode_type", "無法確認回應方法的泛型解碼型別", location, flow)
                results.append(UNKNOWN)
            for target in types:
                for selected in self.mapped_accessor({**binding, "type": target.name}, node, (value,), location):
                    results.append(replace(selected, type_arguments=target.arguments))
        return _unique(results) if resolved else None

    def logging_call(self, node: dict, frame: Frame, signature: str | None) -> bool:
        configured = self.java.get("logging", [])
        if signature is not None and signature in configured:
            return True
        receiver = node.get("receiver", {})
        owner = self.receiver_owner(node, ())
        if owner and f"{owner}#{node.get('method')}/{len(node['args'])}" in configured:
            return True
        known_logger = owner in _LOGGERS or receiver.get("type_hint") in _LOGGERS
        lombok_logger = (receiver.get("name") == "log" and receiver.get("key") is None
                         and self.model["methods"][frame.symbol]["lombok_logger"])
        return ((known_logger or lombok_logger) and node.get("method") in _LOG_LEVELS | _LOG_CHECKS
                or signature == "java.lang.Throwable#printStackTrace()")

    def helper(self, signature: str, node: dict, frame: Frame, receiver: Values, args: list[Values]) -> Values:
        method = self.model["methods"][signature]
        location = frame.location(node)
        if signature in frame.stack or len(frame.stack) >= _MAX_HELPERS:
            self.stop("helper_limit", "Java 輔助方法進入遞迴或超過展開上限", node, frame)
        if (len(args) != len(method["parameters"])
                or any(isinstance(value, Builder) for values in [receiver, *args] for value in values)):
            self.stop("unresolved_arguments", "無法跨方法追蹤呼叫參數或可變建構器", node, frame)
        callee = Frame(signature, (*frame.stack, signature), (*frame.call_chain, location.key))
        callee.beans = {key: members.copy() for key, members in frame.beans.items()}
        callee.this = receiver[0] if len(receiver) == 1 else UNKNOWN
        callee.values.update({parameter["key"]: values for parameter, values in zip(method["parameters"], args)})
        returned = self.run_method(method, callee)
        if not returned:
            raise UnresolvedBranch
        beans = {}
        ambiguous = set()
        for result in returned:
            for key, members in result.frame.beans.items():
                if key in beans and beans[key] != members:
                    ambiguous.add(key)
                    beans[key] = {name: value for name, value in beans[key].items() if members.get(name) == value}
                else:
                    beans[key] = members
        frame.beans.update(beans)
        results = _unique(value for result in returned for value in result.values)
        if ambiguous:
            self.gap("ambiguous_mutation", "輔助方法有多種物件狀態，僅保留各分支一致的欄位", location,
                     **self.invocation_details(node))
        if any(isinstance(value, Builder) for value in results):
            self.stop("unresolved_builder", "跨方法傳回的可變建構器缺少追蹤證據", node, frame)
        if len(results) > _MAX_BRANCHES:
            self.stop("extraction_limit", "Java 輔助方法的回傳值超過擷取上限", node, frame)
        return results

    def new_bean(self, type_name: str, frame: Frame, *, building: bool = False) -> Bean:
        self.next_bean += 1
        bean = Bean(self.next_bean, type_name, building)
        frame.beans[bean.key] = {}
        return bean

    def read_field(self, receiver: Value, field: dict, location: Location, frame: Frame) -> Values:
        if isinstance(receiver, Bean):
            member = frame.beans[receiver.key].get(field["name"])
            if member is not None:
                return member[0]
        if isinstance(receiver, Reference):
            values = self.member(receiver, field["name"], field["wire"], location)
            model_type = JavaType(receiver.type_name or "java.lang.Object", receiver.type_arguments)
            bound_field = self.bean_fields(model_type).get(field["name"], field)
            target = bound_field.get("resolved_type", JavaType(field["type"]))
            return tuple(replace(value, type_name=target.name, type_arguments=target.arguments)
                         if isinstance(value, Reference) else value for value in values)
        return (Scalar(),) if field["type"] in _SCALAR_TYPES else (UNKNOWN,)

    def bean_fields(self, owner: JavaType, seen: frozenset[str] = frozenset()) -> dict:
        bean = self.model["beans"].get(owner.name)
        if bean is None or owner.name in seen:
            return {}
        parent = bean["parent"]
        bindings = dict(zip(bean["type_parameters"], owner.arguments))
        fields = self.bean_fields(_java_type(parent).substitute(bindings), seen | {owner.name}) if parent else {}
        fields.update({name: {**field, "resolved_type": _java_type(field["value_type"]).substitute(bindings)}
                       for name, field in bean["fields"].items()})
        return fields

    def write_field(self, bean: Bean, field: dict, values: Values, location: Location, frame: Frame) -> None:
        frame.beans[bean.key][field["name"]] = (values, location)
        for value in values:
            for flow in dependencies(value):
                if flow.site and flow.path:
                    self.use("derive" if flow.transformation else "forward", flow, location,
                             behavior="local_assignment", aliases=[{"path": list(flow.path), "alias": [field["wire"]]}])

    def bean_call(self, node: dict, frame: Frame, receivers: Values, args: list[Values]) -> Values | None:
        if node.get("signature") in self.model["methods"]:
            return None
        method = node.get("method")
        if method is None:
            return None
        location = frame.location(node)
        if len(receivers) == 1 and isinstance(receivers[0], Bean) and receivers[0].building:
            builder = receivers[0]
            if method == "build" and not args:
                bean = self.new_bean(builder.type_name, frame)
                frame.beans[bean.key].update(frame.beans[builder.key])
                return (bean,)
            field = self.model["beans"][builder.type_name]["fields"].get(method)
            if field and len(args) == 1:
                self.write_field(builder, field, args[0], location, frame)
                return receivers
        descriptor = node.get("receiver", {})
        owner = node.get("owner") or descriptor.get("type_name") or descriptor.get("type") or descriptor.get("type_hint")
        if len(receivers) == 1 and isinstance(receivers[0], (Bean, Reference)):
            owner = receivers[0].type_name or owner
        bean_type = self.model["beans"].get(owner)
        if bean_type is None:
            return None
        if bean_type["builder"] and method == "builder" and not args:
            return (self.new_bean(owner, frame, building=True),)
        for name, field in self.bean_fields(JavaType(owner)).items():
            suffix = name[0].upper() + name[1:]
            getter = method == "get" + suffix or (field["type"] == "boolean" and method == "is" + suffix)
            if field["getter"] and getter and not args:
                return _unique(value for receiver in receivers for value in self.read_field(receiver, field, location, frame))
            if field["setter"] and method == "set" + suffix and len(args) == 1:
                if len(receivers) == 1 and isinstance(receivers[0], Bean):
                    self.write_field(receivers[0], field, args[0], location, frame)
                    return (UNKNOWN,)
        return None

    def builder_call(self, receiver: Values, args: list[Values], node: dict, frame: Frame) -> Values:
        if len(receiver) == 1 and isinstance(receiver[0], Builder) and receiver[0].key in frame.builders:
            builder = receiver[0]
            text = frame.builders[builder.key]
            if node["method"] == "toString" and not args:
                return (text,)
            if node["method"] == "append" and len(args) == 1 and len(args[0]) == 1:
                argument = self.scalar_arguments(node["args"][0], args[0])[0]
                if argument is UNKNOWN and "type" not in node["args"][0]:
                    self.gap("untyped_builder_argument", "字串建構引數缺型別，以動態片段保留其位置", frame.location(node))
                    argument = Scalar()
                suffix = text_parts(argument)
                if suffix is not None:
                    frame.builders[builder.key] = join_text((*text.parts, *suffix), frame.location(node))
                    return receiver
        self.stop("unresolved_builder", "無法追蹤字串建構器的變更或別名", node, frame)

    def member(self, value: Value, name: str, wire: str, location: Location) -> Values:
        if isinstance(value, Object):
            for member, _, values in value.members:
                if member == name:
                    return values
            return (None,)
        if isinstance(value, Reference):
            flow = replace(value.flow, path=(*value.flow.path, wire))
            aliases = [{"path": list(flow.path), "alias": [name]}] if wire != name else None
            self.use("read", flow, location, aliases=aliases)
            return (Reference(flow),)
        return (UNKNOWN,)

    def map_access(self, receiver: Values, keys: Values, node: dict, frame: Frame) -> Values:
        location = frame.location(node)
        values = []
        for value, candidate in self.combinations([receiver, keys], node, frame):
            key = literal_string(candidate)
            if key is None:
                flow = value.flow if isinstance(value, Reference) else None
                self.gap("dynamic_key", "JSON 欄位名稱在執行期決定，無法確認這次會讀取哪個欄位", location, flow)
                values.append(UNKNOWN)
            elif node["method"] == "containsKey" and isinstance(value, Reference):
                flow = replace(value.flow, path=(*value.flow.path, key))
                self.use("validate", flow, location, behavior="presence_check")
                values.append(self.derived((Reference(flow),), location))
            elif node["method"] == "containsKey" and isinstance(value, Object):
                values.append(any(name == key for name, _, _ in value.members))
            elif node["method"] == "get":
                values.extend(self.member(value, key, key, location))
            else:
                values.append(UNKNOWN)
        return _unique(values)

    def use(self, kind: str, flow: Flow, location: Location, *, source: dict | None = None, **parameters) -> None:
        if flow.site:
            parameters["call_site"] = flow.site
        self.relation(kind, source or self.endpoint(self.operation),
                      self.endpoint(flow.operation, flow.direction, flow.path), location, **parameters)

    def client(self, node: dict, frame: Frame, binding: dict, args: list[Values]) -> Values:
        location = frame.location(node)
        site = ">".join((*frame.call_chain, location.key))
        response = binding.get("response", "opaque")
        if response == "decoded_record" and node.get("type") not in self.model["records"]:
            response = "opaque"
        if response == "decoded_map" and node.get("type") != "java.util.Map":
            response = "opaque"
        resolved: list[tuple[str, dict | None]] = []
        unresolved = False
        if "operation" in binding:
            resolved.append((binding["operation"], None))
        else:
            index = binding.get("url_argument", 0)
            if not 0 <= index < len(args):
                raise ValueError(f"{node['signature']} 的 url_argument 超出參數範圍")
            for value in args[index]:
                parts = text_parts(value)
                if parts is None:
                    unresolved = True
                    continue
                path, query = split_url(parts)
                matches = []
                for op in self.operations.values():
                    if op["protocol"] == "http" and op["method"] == binding["method"]:
                        route = route_matches(op["route"], path)
                        if route is not None:
                            matches.append((op["id"], route))
                if len(matches) == 1:
                    target, route = matches[0]
                    resolved.append((target, {**route, **query} if query is not None else None))
                else:
                    unresolved = True
                    if matches:
                        self.gap("ambiguous_route", "HTTP 路徑符合多個已登錄操作，需確認路由或 API 版本", location)
        if unresolved:
            self.gap("unresolved_route", "HTTP 路徑無法唯一對應已登錄的操作", location)
        values: list[Value] = [UNKNOWN] if unresolved else []
        for target, bindings in resolved:
            call = self.calls.setdefault((site, target), Call(target, site, location, response,
                                                              binding.get("response_methods", {})))
            call.requests.append({path: join_text(parts, location) for path, parts in bindings.items()}
                                 if bindings is not None else None)
            origin = Flow(target, "output", (), site)
            type_name = node.get("type") or node.get("type_hint")
            for argument in args:
                if len(argument) == 1 and isinstance(argument[0], JavaType) and type_name in (None, "<any>", "java.lang.Object"):
                    type_name = argument[0].name
            if response == "opaque":
                self.gap("opaque_decoder", "可確認呼叫操作，但缺少回應解析與欄位映射證據", location, origin,
                         response_type=type_name)
            values.append(Reference(origin, type_name, opaque=response == "opaque"))
        return _unique(values)

    def return_value(self, value: Value, path: Field, location: Location, frame: Frame,
                     visited: frozenset[int] = frozenset()) -> None:
        if path:
            self.endpoint(self.operation, "output", path)
            if isinstance(value, Reference):
                name = value.type_name
            elif isinstance(value, Text):
                name = "java.lang.String"
            else:
                name = {str: "java.lang.String", bool: "boolean", int: "int", float: "double"}.get(type(value))
            self.record_type("output", path, name, location)
        if isinstance(value, Object):
            for _, wire, values in value.members:
                for member in values:
                    self.return_value(member, (*path, wire), location, frame, visited)
            return
        if isinstance(value, Bean) and not value.building:
            if value.key in visited:
                self.gap("cyclic_object", "回傳物件的欄位形成迴圈", location)
                return
            for name, (members, point) in frame.beans[value.key].items():
                wire = self.bean_fields(JavaType(value.type_name))[name]["wire"]
                for member in members:
                    self.return_value(member, (*path, wire), point, frame, visited | {value.key})
            return
        if isinstance(value, Reference):
            flow = value.flow
            if value.opaque:
                return
            fields = self.operations[flow.operation]["inputs" if flow.direction == "input" else "outputs"]
            matched = [tuple(candidate) for candidate in fields if tuple(candidate[:len(flow.path)]) == flow.path]
            if not matched and flow.path:
                matched = [flow.path]
            if not matched:
                self.gap("unmodeled_response_fields", "程式傳遞整包回應，快照未提供可對應的欄位", location, flow)
            for original in matched:
                destination = (*path, *original[len(flow.path):])
                self.return_flow(replace(flow, path=original), destination, location,
                                 whole_object=not flow.path or original != flow.path)
            return
        for flow in dependencies(value):
            self.return_flow(flow, path, location)

    def record_type(self, direction: str, path: Field, name: str | None, location: Location) -> None:
        if name:
            values = self.model["enums"].get(name)
            if values:
                name = "enum:" + _canonical(sorted(values))
            self.field_sources.setdefault((self.operation, direction, path), []).append((name, location))

    def return_flow(self, flow: Flow, path: Field, location: Location, *, whole_object: bool = False) -> None:
        if not path or not flow.path:
            self.gap("unmodeled_result", "來源或回傳值缺少可對應的結構化欄位路徑", location, flow)
            return
        details = {"behavior": "whole_object"} if whole_object else {}
        aliases = [{"path": list(flow.path), "alias": list(path)}] if path != flow.path else None
        self.use("derive" if flow.transformation else "forward", flow, flow.transformation or location,
                 source=self.endpoint(self.operation, "output", path), aliases=aliases, **details)

    def finish_call(self, call: Call) -> None:
        known_requests = [request for request in call.requests if request is not None]
        request_complete = len(call.requests) == len(known_requests)
        request_paths = sorted({path for request in known_requests for path in request})
        query = {}
        for path in request_paths:
            provided = [request[path] for request in known_requests if path in request]
            presence = "conditional" if len(provided) != len(known_requests) else "always"
            if not request_complete:
                presence = "unknown"
            for text in set(provided):
                self.request_argument(call, path, text, presence)
            if path[0] == "query" and presence == "always":
                alternatives = {literal_string(text) for text in provided}
                if len(alternatives) == 1 and None not in alternatives:
                    query[path[1]] = alternatives.pop()

        projection = {}
        expansions = {}
        aliases = {}
        for relation in self.relations.values():
            target = relation["target"]
            evidence = relation["evidence"]
            params = evidence["parameters"]
            if (relation["source"]["operation"] != self.operation or target["operation"] != call.target
                    or target.get("direction") != "output" or params.get("call_site") != call.site):
                continue
            field = target["path"]
            projection[_canonical(field)] = field
            if params.get("behavior") == "whole_object":
                expansions[_canonical(field)] = field
            for alias in evidence.get("aliases", []):
                aliases[_canonical(alias)] = alias

        response_complete = call.response != "opaque" and not any(
            gap["evidence"]["parameters"].get("call_site") == call.site
            and gap["scope"]["operation"] == call.target for gap in self.gaps.values()
        )
        evidence = call.location.evidence(call_site=call.site, response_complete=response_complete,
                                          request_complete=request_complete)
        if query:
            evidence["parameters"]["query"] = query
        evidence["projection"] = [projection[key] for key in sorted(projection)]
        if expansions:
            evidence["expansions"] = [expansions[key] for key in sorted(expansions)]
        if aliases:
            evidence["aliases"] = [aliases[key] for key in sorted(aliases)]
        relation = {"kind": "call", "source": self.endpoint(self.operation),
                    "target": self.endpoint(call.target), "evidence": evidence}
        self.relations[_canonical(relation)] = relation

    def request_argument(self, call: Call, path: Field, text: Text, presence: str) -> None:
        arguments = dependencies(text)
        target = Flow(call.target, "input", path, call.site)
        local = [flow for flow in arguments if flow.site is None and flow.path]
        for flow in local or [None]:
            source = self.endpoint(self.operation, "input", flow.path) if flow else self.endpoint(self.operation)
            transformation = flow.transformation if flow else None
            self.use("derive" if transformation else "forward", target, transformation or call.location,
                     source=source, behavior="argument", presence=presence)
        for flow in arguments:
            if not flow.site:
                continue
            if not flow.path:
                self.gap("unmodeled_argument", "HTTP 參數使用整包回應，無法定位個別來源欄位", call.location, flow)
                continue
            sink = {**self.endpoint(call.target, "input", path), "call_site": call.site}
            self.use("derive" if flow.transformation else "forward", flow, flow.transformation or call.location,
                     behavior="request_argument", sink=sink, presence=presence)


def _check_configuration(config: dict) -> None:
    operations = {operation["id"]: operation for operation in config["operations"]}
    if len(operations) != len(config["operations"]):
        raise ValueError("操作識別碼不可重複")
    for operation in operations.values():
        if operation["protocol"] != "http" or not operation.get("method") or not operation.get("route"):
            raise ValueError("Dogstack 操作須提供 HTTP 方法及路由樣板")
        declared_types = operation.get("field_types", {})
        for direction, fields in declared_types.items():
            if direction not in ("input", "output") or not isinstance(fields, dict):
                raise ValueError("field_types 須依 input 與 output 宣告")
            allowed = {field_path(path) for path in operation["inputs" if direction == "input" else "outputs"]}
            if any(path not in allowed or not isinstance(name, str) or not name for path, name in fields.items()):
                raise ValueError("field_types 須指向已登記的欄位並提供型別")
    for signature, client in config.get("http_clients", {}).items():
        if client.get("response", "opaque") not in {"decoded_map", "decoded_record", "opaque"}:
            raise ValueError(f"{signature} 的 response 必須為 decoded_map、decoded_record 或 opaque")
        if ("operation" in client) == ("method" in client):
            raise ValueError(f"{signature} 必須設定 operation 或 HTTP method 其中之一")
        if "operation" in client and client["operation"] not in operations:
            raise ValueError(f"{signature} 的 operation 未登錄")
        if "url_argument" in client and type(client["url_argument"]) is not int:
            raise ValueError(f"{signature} 的 url_argument 必須是整數")
    for name, profile in config["snapshots"].items():
        for operation, binding in profile["handlers"].items():
            if operation not in operations or operations[operation]["provider"] != profile["service"]:
                raise ValueError(f"{name} 的 handler 必須對應同服務的操作")
            for path in binding.get("parameters", {}).values():
                if not isinstance(path, list) or not path or any(not isinstance(part, str) for part in path):
                    raise ValueError(f"{name} 的 Java 參數映射必須使用非空的欄位路徑陣列")


def extract_java_snapshots(root: Path, config: dict, snapshot_ids: Iterable[str], *, commit: str,
                           bindings: Path | None = None) -> dict[str, dict]:
    """Index a set of service profiles, sharing one read of the Java source model."""
    config = java_config(config, bindings)
    _check_configuration(config)
    validate_java_bindings(config)
    ids = list(dict.fromkeys(snapshot_ids))
    if not ids:
        return {}
    profiles = config["snapshots"]
    for snapshot_id in ids:
        if snapshot_id not in profiles:
            raise ValueError(f"找不到 Java 擷取設定 {snapshot_id!r}")
    java = config.get("java", {})
    model = read_sources(Path(root), config["sources"], classpath=java.get("classpath", []), sourcepath=java.get("sourcepath", []))
    return _build_java_snapshots(config, ids, commit=commit, model=model)


def _build_java_snapshots(config: dict, ids: Iterable[str], *, commit: str, model: dict) -> dict[str, dict]:
    profiles = config["snapshots"]
    fallback_file = model["files"][0]
    snapshots = {}
    for snapshot_id in ids:
        profile = profiles[snapshot_id]
        relevant_config = {**config, "snapshots": {snapshot_id: profile}}
        config_digest = "sha256:" + hashlib.sha256(_canonical(relevant_config).encode("utf-8")).hexdigest()
        operations = json.loads(_canonical(config["operations"]))
        extraction = Extraction(model, operations, config.get("http_clients", {}), config.get("java", {}))
        for operation, handler in sorted(profile["handlers"].items()):
            extraction.handler(operation, handler, fallback_file)
        snapshots[snapshot_id] = build_snapshot(
            extraction, service=profile["service"], repo=config["repo"], commit=commit,
            config_digest=config_digest, audiences=config.get("audiences", []),
        )
    return snapshots


def extract_java(root: Path, config: dict, snapshot_id: str, *, commit: str, bindings: Path | None = None) -> dict:
    """Build one verified Dogstack snapshot from configured Java source."""
    return extract_java_snapshots(root, config, [snapshot_id], commit=commit, bindings=bindings)[snapshot_id]
