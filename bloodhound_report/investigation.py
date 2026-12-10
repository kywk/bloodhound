"""Validate the fields submitted by the investigation form."""

from dataclasses import dataclass
import json
import re

from .adapter import InvestigationError, Selection, parse_instant


KINDS = {
    "remove": "移除欄位",
    "type_change": "變更型別",
    "add_enum_value": "新增列舉值",
    "semantic_change": "變更語意",
    "retire": "下架操作",
}
DIRECTIONS = {"request": "請求", "response": "回應"}
FORM_FIELDS = (
    "provider", "protocol", "operation", "version", "kind", "direction", "field",
    "new_type", "enum_value", "example_response", "detail", "scope", "snapshots", "environment", "at",
)


@dataclass(frozen=True)
class Investigation:
    selection: Selection
    change: dict

    @classmethod
    def from_form(cls, fields: dict[str, str]) -> "Investigation":
        def read(key, limit=512):
            value = fields.get(key, "").replace("\r\n", "\n").replace("\r", "\n").strip()
            if len(value) > limit:
                raise InvestigationError("有欄位超過可接受的長度。")
            return value

        provider = read("provider")
        protocol = read("protocol", 64)
        operation = read("operation")
        version = read("version", 128)
        kind = read("kind", 64)
        if not provider or not operation:
            raise InvestigationError("請填寫提供端快照及操作名稱。")
        if not re.fullmatch(r"[a-z][a-z0-9+._-]*", protocol):
            raise InvestigationError("請填寫有效的小寫協定名稱，例如 http 或 grpc。")
        if kind not in KINDS:
            raise InvestigationError("請選擇變更種類。")

        change = {
            "providerSnapshot": provider,
            "protocol": protocol,
            "operation": operation,
            "kind": kind,
        }
        if version:
            change["version"] = version
        if kind != "retire":
            direction, field = read("direction"), read("field")
            if direction not in DIRECTIONS or not field:
                raise InvestigationError("請指定請求或回應及其欄位路徑。")
            change.update(direction=direction, field=_field_path(field))
        if kind == "type_change":
            new_type = read("new_type", 1024)
            if not new_type:
                raise InvestigationError("請填寫變更後的欄位型別。")
            change["new_type"] = new_type
        if kind == "add_enum_value":
            value = read("enum_value")
            if not value:
                raise InvestigationError("請填寫新增的列舉值。")
            change["value"] = value
            example = read("example_response", 8192)
            if example:
                try:
                    response = json.loads(example, parse_constant=_reject_constant)
                except (ValueError, RecursionError) as error:
                    raise InvestigationError("重播用回應須為有效的 JSON 物件。") from error
                if not isinstance(response, dict):
                    raise InvestigationError("重播用回應須為 JSON 物件。")
                change["example_response"] = response
        detail = read("detail", 2048)
        if detail:
            change["detail"] = detail

        mode = fields.get("scope")
        if mode == "deployment":
            environment = read("environment", 128)
            if not environment:
                raise InvestigationError("請填寫部署環境。")
            selection = Selection(environment=environment, at=parse_instant(read("at", 64)))
        elif mode == "snapshots":
            snapshots = tuple(dict.fromkeys(
                handle for entry in read("snapshots", 8192).split(",") if (handle := entry.strip())
            ))
            if not snapshots:
                raise InvestigationError("請填寫至少一個快照識別碼。")
            selection = Selection(snapshots=snapshots)
        else:
            raise InvestigationError("請選擇快照範圍的指定方式。")
        return cls(selection, change)


def _field_path(field: str) -> list:
    # JSON arrays preserve literal dots in keys and Dogstack's null array segment.
    if field.startswith("["):
        try:
            segments = json.loads(field)
        except ValueError as error:
            raise InvestigationError("欄位路徑陣列須為有效的 JSON。") from error
    else:
        segments = field.split(".")
        if any(not segment for segment in segments):
            raise InvestigationError("點分隔的欄位路徑不可包含空白段。")
    if not isinstance(segments, list) or not segments or any(
        part is not None and not isinstance(part, str) for part in segments
    ):
        raise InvestigationError("欄位路徑須以點分隔，或使用含字串或 null 的 JSON 陣列。")
    return segments


def _reject_constant(value: str):
    raise ValueError(f"Invalid JSON constant: {value}")
