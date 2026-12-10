"""Follow field evidence in Dogstack's authorized version scope."""

from collections import defaultdict, deque
from collections.abc import Mapping
from dataclasses import dataclass
import json

from .field_types import ContractType, contract_type
from .knowledge import Knowledge


_IDENTITY_FIELDS = ("provider", "protocol", "version", "method", "route", "name")
_DIRECTIONS = {"request": "input", "response": "output"}
_FIELDS = {"input": "inputs", "output": "outputs"}
_CHANGE_KINDS = ("remove", "type_change", "add_enum_value", "semantic_change", "retire")
_FLOW_KINDS = ("forward", "derive")


def _key(item):
    return json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _identity(operation):
    if operation.get("canonical_id"):
        return operation["canonical_id"]
    return tuple(operation.get(field) for field in _IDENTITY_FIELDS)


def _label(operation):
    if operation["protocol"] == "http":
        return f"{operation['method']} {operation['route']}"
    return operation["name"]


def _parameters(item):
    return item["evidence"].get("parameters", {})


def _site(item):
    site = _parameters(item).get("call_site")
    return site if isinstance(site, str) and site else None


def _source_position(item):
    evidence = item["evidence"]
    return (
        evidence["file"], evidence.get("line"), evidence.get("symbol"),
        _parameters(item).get("column"),
    )


def _prefix(parent, child):
    return child[:len(parent)] == parent


def _overlaps(left, right):
    return _prefix(left, right) or _prefix(right, left)


def _path(value):
    if isinstance(value, str) and value:
        return (value,)
    if isinstance(value, list) and value and all(
        part is None or isinstance(part, str) for part in value
    ):
        return tuple(value)
    raise ValueError("field 須為欄位名稱或非空的欄位路徑陣列")


@dataclass(frozen=True)
class _State:
    snapshot: str
    operation: str
    direction: str | None
    path: tuple = ()
    # A derived argument changes one invocation. Its handler's response returns to that caller.
    request_site: tuple[str, str, str | None] | None = None

    def endpoint(self):
        endpoint = {"snapshot": self.snapshot, "operation": self.operation}
        if self.direction:
            endpoint.update(direction=self.direction, path=list(self.path))
        return endpoint


@dataclass(frozen=True)
class _Call:
    snapshot: str
    relation: dict
    uses: tuple
    unlinked: tuple


@dataclass(frozen=True)
class _Step:
    row: dict
    hop: dict
    continuation: _State | None = None
    gap: str | None = None


def _row(snapshot, operation, status, reason, explanation, stop, **details):
    return {
        "snapshot": snapshot,
        "operation": operation,
        "status": status,
        "reason": reason,
        "explanation": explanation,
        "stop": stop,
        **details,
    }


class _Index:
    """Index callers by wire identity, retaining caller-local operation IDs."""

    def __init__(self, snapshots):
        self.snapshots = []
        self.operations = {}
        self.owners = defaultdict(list)
        self.incoming = defaultdict(list)
        self.outgoing = {}
        self.local_flows = defaultdict(list)
        self.orphan_uses = defaultdict(list)
        self.remote_gaps = defaultdict(list)
        self.gaps = []
        self.gaps_by_snapshot = defaultdict(list)
        for handle, snapshot in sorted(snapshots.items()):
            if snapshot is None or snapshot.get("indexed") is False:
                self.snapshots.append({"id": handle, "indexed": False, **(snapshot or {})})
                self._add_gap({
                    "snapshot": handle, "kind": "unindexed_snapshot",
                    "reason": "所選服務版本尚無可用的證據快照",
                })
                continue
            self.snapshots.append({
                "id": handle, "indexed": True,
                **{name: snapshot[name] for name in ("service", "repo", "commit", "content_digest", "authorization")
                   if name in snapshot},
            })
            operations = {operation["id"]: operation for operation in snapshot["operations"]}
            self.operations[handle] = operations
            for operation in sorted(operations.values(), key=lambda item: item["id"]):
                if operation["provider"] == snapshot["service"]:
                    self.owners[_identity(operation)].append((handle, operation["id"]))
            for gap in sorted(snapshot["coverage_gaps"], key=_key):
                self._add_gap({**gap, "snapshot": handle})
                scope = gap.get("scope")
                if scope and operations[scope["operation"]]["provider"] != snapshot["service"]:
                    self.remote_gaps[_identity(operations[scope["operation"]])].append(
                        self.gaps[-1]
                    )
            self._index_calls(handle, operations, snapshot["relations"])

    def _add_gap(self, gap):
        self.gaps.append(gap)
        self.gaps_by_snapshot[gap["snapshot"]].append(gap)

    def _index_calls(self, handle, operations, relations):
        calls = defaultdict(list)
        uses = defaultdict(list)
        for relation in sorted(relations, key=_key):
            source, target = relation["source"], relation["target"]
            pair = source["operation"], target["operation"]
            if pair[0] == pair[1] and target.get("direction") == "input" and _site(relation) is None:
                self.local_flows[(handle, pair[0])].append(relation)
                continue
            bucket = calls if relation["kind"] == "call" else uses
            bucket[pair].append(relation)
        for pair, sites in calls.items():
            self.outgoing[(handle, *pair)] = sites
            counts = defaultdict(int)
            for call in sites:
                counts[_site(call)] += 1
            by_site = defaultdict(list)
            unlinked = []
            for relation in uses[pair]:
                site = _site(relation)
                if site is None and len(sites) == 1:
                    by_site[_site(sites[0])].append(relation)
                elif site is not None and counts[site] == 1:
                    by_site[site].append(relation)
                else:
                    unlinked.append(relation)
            target = operations[pair[1]]
            for call in sites:
                self.incoming[_identity(target)].append(
                    _Call(handle, call, tuple(by_site[_site(call)]), tuple(unlinked))
                )
        for pair, orphan_uses in uses.items():
            if pair not in calls:
                self.orphan_uses[_identity(operations[pair[1]])].append(
                    (handle, pair[0], orphan_uses)
                )

    def visible_gaps(self, call, state):
        source = call.relation["source"]["operation"]
        target = call.relation["target"]["operation"]
        for gap in self.gaps_by_snapshot[call.snapshot]:
            site = _site(gap)
            if site and site != _site(call.relation):
                continue
            scope = gap.get("scope")
            if scope is None:
                yield gap
            elif scope["operation"] == target:
                if self.matches_scope(scope, state):
                    yield gap
            elif scope["operation"] == source:
                yield gap

    def has_owned_scope(self, gap):
        endpoint = gap.get("scope")
        if endpoint is None:
            return True
        handle = gap["snapshot"]
        operation = self.operations[handle][endpoint["operation"]]
        return (handle, operation["id"]) in self.owners[_identity(operation)]

    @staticmethod
    def matches_scope(scope, state):
        return "path" not in scope or (
            scope["direction"] == state.direction and _overlaps(state.path, tuple(scope["path"]))
        )


class _Traversal:
    def __init__(self, index, change, root):
        self.index = index
        self.change = change
        self.kind = change["kind"]
        self.root = root
        self.expanded = {}

    def steps(self, state):
        if state not in self.expanded:
            self.expanded[state] = self._expand(state)
        return self.expanded[state]

    def _expand(self, state):
        steps = []
        if state.direction == "input" and (state.request_site or state == self.root):
            steps.extend(self._handler_steps(state))
            if state.request_site:
                return steps
        operation = self.index.operations[state.snapshot][state.operation]
        identity = _identity(operation)
        steps.extend(
            step
            for call in self.index.incoming.get(identity, ())
            if state.request_site is None or state.request_site == (
                call.snapshot, call.relation["source"]["operation"], _site(call.relation)
            )
            for step in self._call_steps(call, state, identity)
        )
        if state.request_site:
            return steps
        attached = {step.gap for step in steps}
        for gap in self.index.remote_gaps.get(identity, ()):
            if _key(gap) not in attached and self.index.matches_scope(gap["scope"], state):
                steps.append(self._standalone(
                    state, gap["snapshot"], None, gap["kind"], gap["reason"],
                    [gap["evidence"]], gap=gap,
                ))
        for snapshot, owner, relations in self.index.orphan_uses.get(identity, ()):
            matches = [
                item["evidence"] for item in relations
                if self.kind == "retire" or self._matches(item, state)
            ]
            if matches:
                steps.append(self._standalone(
                    state, snapshot, owner, "unlinked_evidence",
                    "欄位證據缺少可確認的呼叫點", matches,
                ))
        return steps

    def _handler_steps(self, state):
        matches = [
            use for use in self.index.local_flows.get((state.snapshot, state.operation), ())
            if self._matches(use, state)
        ]
        provider = _State(state.snapshot, state.operation, None)
        for use in matches:
            if self._shadowed_forward(use, state, matches) or any(self._supports(use, behavior) for behavior in matches):
                continue
            supporting = [item for item in matches if self._supports(item, use)]
            yield self._use_step(None, state, provider, use, supporting)
        gaps = [
            gap for gap in self.index.gaps_by_snapshot[state.snapshot]
            if "scope" not in gap or (
                gap["scope"]["operation"] == state.operation
                and self.index.matches_scope(gap["scope"], state)
            )
        ]
        for gap in gaps:
            yield self._standalone(
                state, state.snapshot, state.operation, gap["kind"], gap["reason"],
                [gap["evidence"]], gap=gap,
            )
        if state.request_site and not matches and not gaps:
            yield self._standalone(
                state, state.snapshot, state.operation, "request_processing_unproven",
                "已定位接收請求的快照，欄位如何影響其處理流程仍待確認", [],
            )

    @staticmethod
    def _standalone(state, snapshot, operation, reason, explanation, evidence, *, gap=None):
        row = _row(snapshot, operation, "unknown", reason, explanation, "coverage_gap")
        if gap:
            row["gap"] = gap
        return _Step(
            row, {
                "from": state.endpoint(), "to": {"snapshot": snapshot, "operation": operation},
                "kind": "unresolved", "evidence": evidence,
            }, gap=_key(gap) if gap else None,
        )

    def _call_steps(self, call, state, identity):
        source = call.relation["source"]["operation"]
        consumer = _State(call.snapshot, source, None)
        owners = self.index.owners[identity]
        if len(owners) > 1:
            yield self._step(
                call, state, consumer, "unknown", "ambiguous_provider_version",
                "呼叫點符合多個已選快照，部署版本對應仍待確認", "provider_version",
                provider_candidates=[
                    {"snapshot": handle, "operation": operation} for handle, operation in owners
                ],
            )
            return
        if self.kind == "retire":
            yield self._step(
                call, state, consumer, "affected", "operation_retired",
                "此呼叫點依賴即將下架的操作", "retired_operation",
            )
            return

        matching = [use for use in call.uses if self._matches(use, state)]
        behaviors = [use for use in matching if use["kind"] != "read"]
        for use in matching:
            if self._shadowed_forward(use, state, matching) or any(
                self._supports(use, behavior) for behavior in behaviors
            ):
                continue
            supporting = [item for item in matching if self._supports(item, use)]
            yield self._use_step(call, state, consumer, use, supporting)

        gaps = list(self.index.visible_gaps(call, state))
        for gap in gaps:
            yield self._step(
                call, state, consumer, "unknown", gap["kind"], gap["reason"], "coverage_gap",
                supporting=(gap,), gap=gap,
            )
        unlinked = [use for use in call.unlinked if self._matches(use, state)]
        if unlinked:
            yield self._step(
                call, state, consumer, "unknown", "unlinked_evidence",
                "欄位證據無法唯一對應到此呼叫點", "coverage_gap", supporting=unlinked,
            )

        completeness = "request_complete" if state.direction == "input" else "response_complete"
        if _parameters(call.relation).get(completeness) is not True:
            if not gaps and not unlinked:
                yield self._step(
                    call, state, consumer, "unknown", "incomplete_coverage",
                    "缺少此呼叫點的完整欄位涵蓋證據", "coverage_gap",
                )
        elif not matching and not gaps and not unlinked:
            yield self._projection_step(call, state, consumer)

    @staticmethod
    def _matches(use, state):
        target = use["target"]
        return target.get("direction") == state.direction and _overlaps(
            state.path, tuple(target["path"])
        )

    @staticmethod
    def _shadowed_forward(use, state, matching):
        source = use["source"]
        if use["kind"] != "forward" or "path" not in source:
            return False
        target_path = tuple(use["target"]["path"])
        if len(target_path) >= len(state.path) or not _prefix(target_path, state.path):
            return False
        position = _source_position(use)
        if position[1] is None:
            return False
        mapped = tuple(source["path"]) + state.path[len(target_path):]
        for candidate in matching:
            if candidate["kind"] != "forward" or _source_position(candidate) != position:
                continue
            other_path = tuple(candidate["target"]["path"])
            other_source = candidate["source"]
            if (
                len(other_path) > len(target_path)
                and _prefix(other_path, state.path)
                and other_source.get("direction") == source["direction"]
                and tuple(other_source["path"]) + state.path[len(other_path):] == mapped
            ):
                return True
        return False

    @staticmethod
    def _supports(item, behavior):
        if behavior["kind"] == "read":
            return False
        if item["kind"] != "read" and not (
            item["kind"] == "validate" and _parameters(item).get("behavior") == "presence_check"
            and behavior["kind"] in _FLOW_KINDS
        ):
            return False
        return _overlaps(tuple(item["target"]["path"]), tuple(behavior["target"]["path"]))

    def _projection_step(self, call, state, consumer):
        projection = call.relation["evidence"].get("projection", [])
        expansions = call.relation["evidence"].get("expansions", [])
        if state.direction == "output" and any(
            _overlaps(state.path, tuple(path)) for path in [*projection, *expansions]
        ):
            return self._step(
                call, state, consumer, "unknown", "unlinked_projection",
                "呼叫點的欄位投影與本次變更重疊，缺少對應的用途或轉傳證據", "coverage_gap",
            )
        if state.direction == "input":
            if self.kind == "semantic_change":
                return self._step(
                    call, state, consumer, "unknown", "request_default_unproven",
                    "此呼叫點省略該欄位，語意變更對伺服端預設行為的影響仍待確認",
                    "unproven_behavior", supporting=call.uses,
                )
            return self._step(
                call, state, consumer, "excluded", "request_field_omitted",
                "完整的送值證據顯示此呼叫點省略該欄位", "request_omitted",
                supporting=call.uses,
            )
        return self._step(
            call, state, consumer, "excluded", "covered_projection",
            "解析、欄位使用及轉傳的證據均未涉及該回應欄位", "unrelated_projection",
            supporting=call.uses,
        )

    def _use_step(self, call, state, consumer, use, supporting):
        target = tuple(use["target"]["path"])
        relation_kind = use["kind"]
        behavior = _parameters(use).get("behavior")
        if target != state.path and _prefix(target, state.path) and relation_kind != "forward":
            return self._step(
                call, state, consumer, "unknown", "nested_use_unproven",
                "只定位到父層欄位用途，子欄位的依賴仍待確認", "coverage_gap", use, supporting,
            )
        if relation_kind in _FLOW_KINDS:
            return self._flow_step(call, state, consumer, use, supporting)
        if behavior == "strict_enum" and relation_kind == "deserialize":
            return self._enum_step(call, state, consumer, use, supporting)
        if self.kind in ("type_change", "add_enum_value"):
            return self._type_step(call, state, consumer, use, supporting)
        if self.kind == "remove" and behavior == "presence_check":
            return self._step(
                call, state, consumer, "affected", "presence_check",
                "程式分支依據此欄位是否有值", "conditional_branch", use, supporting,
            )
        return self._step(
            call, state, consumer, "unknown", "behavior_unproven",
            "已定位欄位使用位置，這項變更對外部行為的影響仍待確認",
            "unproven_behavior", use, supporting,
        )

    def _flow_step(self, call, state, consumer, use, supporting):
        source = use["source"]
        target = tuple(use["target"]["path"])
        suffix = state.path[len(target):] if _prefix(target, state.path) else ()
        destination = None
        sink = None
        if "path" in source:
            destination = _State(
                consumer.snapshot, consumer.operation, source["direction"], tuple(source["path"]) + suffix,
                request_site=state.request_site if call is None else None,
            )
        else:
            sink_input = _parameters(use).get("sink")
            resolved_sink = self._sink(consumer, sink_input, suffix)
            if resolved_sink:
                sink, outbound = resolved_sink
                supporting = [*supporting, outbound]
            elif sink_input and "operation" not in sink_input and use.get("sink_evidence") and not suffix:
                sink = {"operation": None, "direction": "input", "path": sink_input["path"]}
                supporting = [*supporting, *({"evidence": source} for source in use["sink_evidence"])]
        if suffix and destination:
            operation = self.index.operations[destination.snapshot][destination.operation]
            fields = operation[_FIELDS[destination.direction]]
            if list(destination.path) not in fields:
                return self._step(
                    call, state, consumer, "unknown", "nested_mapping_unproven",
                    "父層結構有轉傳證據，對應的下游子欄位尚未收錄", "coverage_gap", use, supporting,
                )
        if _parameters(use).get("sink") is not None and sink is None:
            return self._step(
                call, state, consumer, "unknown", "unresolved_sink",
                "後續請求參數的操作或欄位無法對應到快照", "coverage_gap", use, supporting,
            )
        details = {"sink": sink} if sink else {}
        out = destination or consumer
        if self.kind in ("type_change", "add_enum_value"):
            accepted = destination if use["kind"] == "forward" else None
            return self._type_step(
                call, state, out, use, supporting, accepted=accepted,
                continuation=destination if state.direction == "output" else None, **details,
            )
        if self.kind == "semantic_change":
            return self._step(
                call, state, out, "unknown", "change_behavior_unproven",
                "已定位欄位映射，判定此變更的效果仍需變更前後的行為證據",
                "unproven_behavior", use, supporting, **details,
            )

        continuation = destination
        if sink:
            explanation, stop = "後續請求的送值取決於此回應欄位", "request_sink"
            if "snapshot" in sink:
                continuation = _State(
                    sink["snapshot"], sink["operation"], "input", tuple(sink["path"]),
                    request_site=(consumer.snapshot, consumer.operation, sink.get("call_site")),
                )
        elif call is None:
            explanation, stop = "提供端輸出取決於收到的請求欄位", "handler_output"
        elif state.direction == "input":
            explanation, stop = "此呼叫點會為變更的請求欄位送值", "request_argument"
        elif destination and use["kind"] == "derive":
            explanation, stop = "消費端輸出取決於此回應欄位的衍生結果", "consumer_output"
        elif destination:
            explanation, stop = "此回應欄位會傳遞到消費端輸出", "consumer_output"
        else:
            return self._step(
                call, state, consumer, "unknown", "destination_unproven",
                "已定位欄位流向，外部輸出或後續請求的位置仍待確認",
                "unproven_behavior", use, supporting,
            )
        return self._step(
            call, state, out, "affected", "field_flow", explanation, stop, use, supporting,
            continuation=continuation, **details,
        )

    def _sink(self, consumer, sink, suffix):
        if not isinstance(sink, dict) or sink.get("direction") != "input":
            return None
        op_id = sink.get("operation")
        path = sink.get("path")
        if not isinstance(op_id, str) or not isinstance(path, list) or not path:
            return None
        operation = self.index.operations[consumer.snapshot].get(op_id)
        path = [*path, *suffix]
        if operation is None or path not in operation["inputs"]:
            return None
        sites = self.index.outgoing.get((consumer.snapshot, consumer.operation, op_id), ())
        if "call_site" in sink:
            sites = [call for call in sites if _site(call) == sink["call_site"]]
        if len(sites) != 1:
            return None
        endpoint = {"operation": op_id, "direction": "input", "path": path}
        site = _site(sites[0])
        if site:
            endpoint["call_site"] = site
        owners = self.index.owners[_identity(operation)]
        if len(owners) == 1:
            handle, owner_id = owners[0]
            if path in self.index.operations[handle][owner_id]["inputs"]:
                endpoint["snapshot"], endpoint["operation"] = handle, owner_id
        return endpoint, sites[0]

    def _field_type(self, state):
        operation = self.index.operations[state.snapshot][state.operation]
        return operation.get("types", {}).get((state.direction, state.path), (None, ()))

    @staticmethod
    def _attach_type(supporting, state, field):
        return [*supporting, *({"evidence": dict(source, snapshot=state.snapshot)} for source in field[1])]

    def _type_step(self, call, state, consumer, use, supporting, *, accepted=None, continuation=None, **details):
        source = self._field_type(state)
        new_name = self.change.get("new_type") if self.kind == "type_change" else None
        old_type, new_type = contract_type(source[0]), contract_type(new_name)
        enum_value = self.change.get("value")
        if self.kind == "add_enum_value" and old_type and old_type.name == "enum" and isinstance(enum_value, str):
            new_type = ContractType("enum", old_type.values | {enum_value})
            new_name = "enum:" + json.dumps(sorted(new_type.values), ensure_ascii=False, separators=(",", ":"))
        facts = self._attach_type(supporting, state, source)
        target = use.get("consumer_type") or (self._field_type(accepted) if accepted else (None, ()))
        if target[1]:
            facts = self._attach_type(facts, accepted or consumer, target)
        target_type = contract_type(target[0])
        types = {"before": source[0], "after": new_name, "consumer": target[0]}
        status, reason = "unknown", "field_type_unproven"
        explanation = "已定位欄位使用，型別相容性仍缺少契約證據。"
        unchanged = old_type is not None and old_type == new_type
        if unchanged:
            status, reason = "excluded", "field_type_compatible"
            explanation = f"變更前後的欄位型別相容（{source[0]} → {new_name}）。"
        elif old_type is not None and new_type is not None:
            if state.direction == "input" and call and new_type.accepts(old_type):
                status, reason = "excluded", "field_type_compatible"
                explanation = f"新請求型別 {new_name} 接受原有型別 {source[0]} 的值。"
            elif (state.direction == "output" or call is None) and target_type and target_type.accepts(old_type):
                if target_type.accepts(new_type):
                    status, reason = "excluded", "field_type_compatible"
                    explanation = f"消費端的 {target[0]} 接受變更後的 {new_name}。"
                else:
                    status, reason = "affected", "field_type_incompatible"
                    explanation = f"變更後的 {new_name} 超出消費端 {target[0]} 接受的型別範圍。"
        stop = "unproven_behavior" if status == "unknown" else "type_check"
        return self._step(
            call, state, consumer, status, reason, explanation, stop, use, facts,
            continuation=continuation if not unchanged and status != "affected" else None,
            type_evidence=types, **details,
        )

    def _enum_step(self, call, state, consumer, use, supporting):
        if self.kind == "type_change":
            return self._type_step(call, state, consumer, use, supporting)
        parameters = _parameters(use)
        source, target = self._field_type(state), use.get("consumer_type", (None, ()))
        provided, accepted = contract_type(source[0]), contract_type(target[0])
        value = self.change.get("value")
        exception = parameters.get("exception")
        facts = self._attach_type(supporting, state, source)
        facts = self._attach_type(facts, consumer, target)
        type_evidence = {"before": source[0], "consumer": target[0], "added": value}
        if (
            self.kind == "add_enum_value" and isinstance(value, str)
            and provided is not None and accepted is not None
            and provided.name == accepted.name == "enum"
            and tuple(use["target"]["path"]) == state.path
        ):
            if value in accepted.values:
                return self._step(
                    call, state, consumer, "excluded", "enum_value_accepted",
                    "此嚴格解析器已接受指定列舉值", "strict_parser", use, facts, type_evidence=type_evidence,
                )
            if isinstance(exception, str) and exception:
                replay = {"value": value, "path": list(state.path)}
                if "example_response" in self.change and state == self.root:
                    replay["example_response"] = self.change["example_response"]
                return self._step(
                    call, state, consumer, "affected", "strict_enum_rejection",
                    "當指定列舉值進入此嚴格解析器時，解析器會拒絕該值", "strict_parser", use, facts,
                    exception=exception, replay=replay, type_evidence=type_evidence,
                )
        return self._step(
            call, state, consumer, "unknown", "parser_behavior_unproven",
            "已定位嚴格解析位置，這項變更是否會觸發解析錯誤仍待確認",
            "unproven_behavior", use, facts, type_evidence=type_evidence,
        )

    def _step(
        self, call, state, consumer, status, reason, explanation, stop, use=None, supporting=(),
        *, continuation=None, gap=None, **details
    ):
        evidence = [call.relation["evidence"]] if call else []
        if use:
            evidence.append(use["evidence"])
        for item in supporting:
            if item["evidence"] not in evidence:
                evidence.append(item["evidence"])
        hop = {
            "from": state.endpoint(), "to": consumer.endpoint(),
            "kind": use["kind"] if use else "call", "evidence": evidence,
        }
        site = _site(call.relation) if call else None
        if site:
            hop["call_site"] = site
        if use and "path" in use["target"] and tuple(use["target"]["path"]) != state.path:
            hop["consumed_path"] = use["target"]["path"]
        if "sink" in details:
            hop["sink"] = details.pop("sink")
        if gap:
            details["gap"] = gap
        row = _row(consumer.snapshot, consumer.operation, status, reason, explanation, stop, **details)
        return _Step(row, hop, continuation, _key(gap) if gap else None)

    def walk(self, max_depth):
        queue = deque([(self.root, (), frozenset({self.root}))])
        while queue:
            state, prefix, visited = queue.popleft()
            steps = self.steps(state)
            if steps and len(prefix) == max_depth:
                yield _row(
                    state.snapshot, state.operation, "unknown", "depth_limit",
                    "已達追蹤跳數上限，此欄位的消費路徑尚待展開", "depth_limit", hops=list(prefix),
                ), None
                continue
            for step in steps:
                hops = (*prefix, step.hop)
                row = {**step.row, "hops": list(hops)}
                if step.continuation in visited:
                    row["stop"] = "cycle"
                elif step.continuation:
                    queue.append((step.continuation, hops, visited | {step.continuation}))
                yield row, step.gap


def _resolve(index, change):
    provider = change["providerSnapshot"]
    selector = change["operation"]
    if provider not in index.operations:
        return {"status": "unindexed"}
    owned = [
        op for op in index.operations[provider].values()
        if (provider, op["id"]) in index.owners[_identity(op)]
        and ("protocol" not in change or op["protocol"] == change["protocol"])
        and ("version" not in change or change["version"] == op.get("version"))
    ]
    # A wire label can match multiple API versions. An ID selects one operation.
    candidates = [op for op in owned if selector in (op["id"], op.get("canonical_id"))]
    if not candidates:
        candidates = [op for op in owned if selector in (_label(op), op.get("name"))]
    if len(candidates) == 1:
        return {"status": "resolved", "operation": candidates[0]}
    if candidates:
        return {"status": "ambiguous", "candidates": sorted(candidates, key=lambda op: op["id"])}
    return {"status": "not_found"}


def analyze(
    connection,
    reader,
    scope,
    change: dict,
    *,
    model_available: bool = False,
    max_depth: int = 16,
    max_paths: int = 1000,
) -> dict:
    """Read the selected versions as the original reader and analyze their field flows."""
    knowledge = Knowledge.load(connection, reader, scope)
    return analyze_knowledge(
        knowledge, change, model_available=model_available, max_depth=max_depth, max_paths=max_paths,
    )


def analyze_knowledge(
    knowledge: Knowledge,
    change: dict,
    *,
    model_available: bool = False,
    max_depth: int = 16,
    max_paths: int = 1000,
) -> dict:
    """Apply deterministic traversal to a single authorized query result."""
    snapshots = knowledge.snapshots
    if not isinstance(snapshots, Mapping) or any(
        not isinstance(handle, str) or not handle for handle in snapshots
    ):
        raise ValueError("snapshots 須使用非空的快照識別名稱")
    if type(max_depth) is not int or max_depth < 0 or type(max_paths) is not int or max_paths < 1:
        raise ValueError("max_depth 須為非負整數，max_paths 須為正整數")
    if type(model_available) is not bool:
        raise ValueError("model_available 須為布林值")
    if not isinstance(change, dict) or any(
        not isinstance(change.get(field), str) or not change[field]
        for field in ("providerSnapshot", "operation", "kind")
    ):
        raise ValueError("變更須指定 providerSnapshot、operation 與 kind")
    provider = change["providerSnapshot"]
    if provider not in snapshots:
        raise ValueError("providerSnapshot 須包含在所選快照範圍")
    if change["kind"] not in _CHANGE_KINDS:
        raise ValueError(f"不支援的變更種類 {change['kind']!r}")
    if "version" in change and (not isinstance(change["version"], str) or not change["version"]):
        raise ValueError("version 須為非空的 API 版本字串")
    if change["kind"] == "type_change" and (
        not isinstance(change.get("new_type"), str) or not change["new_type"].strip()
    ):
        raise ValueError("變更型別須提供 new_type。")
    direction, path = None, ()
    if change["kind"] != "retire":
        direction = _DIRECTIONS.get(change.get("direction")) if isinstance(
            change.get("direction"), str
        ) else None
        if direction is None:
            raise ValueError("direction 須為 request 或 response")
        path = _path(change.get("field"))

    index = _Index(snapshots)
    resolution = _resolve(index, change)
    if "operation" in resolution:
        resolution["operation"] = _public_operation(resolution["operation"])
    if "candidates" in resolution:
        resolution["candidates"] = [_public_operation(op) for op in resolution["candidates"]]
    report = {
        "change": dict(change), "resolution": resolution, "snapshots": index.snapshots,
        "model": {"available": model_available}, "coverage_gaps": index.gaps, "results": [],
        "limits": {"max_depth": max_depth, "max_paths": max_paths, "truncated": False},
    }
    results = report["results"]
    rows = ()
    if resolution["status"] == "resolved":
        operation = resolution["operation"]
        root = _State(provider, operation["id"], direction, path)
        if direction and not any(_prefix(path, tuple(field)) for field in operation[_FIELDS[direction]]):
            results.append(_row(
                provider, operation["id"], "unknown", "field_not_indexed",
                "所選操作的契約尚未收錄此欄位路徑", "field_selection", hops=[],
            ))
        else:
            walker = _Traversal(index, change, root)
            rows = walker.walk(max_depth)
    elif resolution["status"] != "unindexed":
        results.append(_row(
            provider, None, "unknown", "operation_" + resolution["status"],
            "無法唯一定位變更操作，請確認所選快照中的操作識別與 API 版本",
            "operation_selection", hops=[],
        ))

    attached = set()
    for row, gap in rows:
        if not _append(report, row, max_paths):
            break
        if gap:
            attached.add(gap)
    else:
        for gap in index.gaps:
            if _key(gap) not in attached and index.has_owned_scope(gap):
                row = _row(
                    gap["snapshot"], gap.get("scope", {}).get("operation"),
                    "unknown", gap["kind"], gap["reason"], "coverage_gap", gap=gap, hops=[],
                )
                if not _append(report, row, max_paths):
                    break

    for row in results:
        if row["operation"] is not None:
            operation = index.operations[row["snapshot"]][row["operation"]]
            row["operation_label"] = _label(operation)
    results.sort(key=lambda row: (
        row["reason"] == "path_limit", row["snapshot"], row["operation"] or "",
    ))
    return report


def _public_operation(operation):
    return {key: value for key, value in operation.items() if key != "types"}


def _append(report, row, max_paths):
    results = report["results"]
    if len(results) == max_paths:
        report["limits"]["truncated"] = True
        results.append(_row(
            row["snapshot"], row["operation"], "unknown", "path_limit",
            "已達報告路徑數量上限，其餘候選路徑尚待展開", "path_limit",
            hops=row["hops"],
        ))
        return False
    if row["reason"] == "depth_limit":
        report["limits"]["truncated"] = True
    results.append(row)
    return True
