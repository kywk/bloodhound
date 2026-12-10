"""Compare value sets for the wire types recorded in Dogstack."""

from dataclasses import dataclass
import json


_ALIASES = {
    "java.lang.string": "string",
    "java.lang.boolean": "boolean",
    "byte": "int8",
    "java.lang.byte": "int8",
    "short": "int16",
    "java.lang.short": "int16",
    "int": "int32",
    "java.lang.integer": "int32",
    "long": "int64",
    "java.lang.long": "int64",
    "float": "float32",
    "java.lang.float": "float32",
    "double": "float64",
    "java.lang.double": "float64",
}
_INTEGERS = ("int8", "int16", "int32", "int64", "integer")
_FLOATS = ("float32", "float64")
_SCALARS = frozenset((*_INTEGERS, *_FLOATS, "number", "string", "boolean", "null"))


@dataclass(frozen=True)
class ContractType:
    name: str
    values: frozenset[str] = frozenset()

    def accepts(self, value_type):
        if self.name == "enum":
            return value_type.name == "enum" and value_type.values <= self.values
        if self.name == value_type.name:
            return True
        if self.name == "string":
            return value_type.name == "enum"
        if self.name == "number":
            return value_type.name in (*_INTEGERS, *_FLOATS)
        for widths in (_INTEGERS, _FLOATS):
            if self.name in widths and value_type.name in widths:
                return widths.index(value_type.name) <= widths.index(self.name)
        return False


def contract_type(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if value.startswith("enum:"):
        try:
            members = json.loads(value.removeprefix("enum:"))
        except (ValueError, RecursionError):
            return None
        if isinstance(members, list) and members and all(isinstance(member, str) for member in members):
            return ContractType("enum", frozenset(members))
        return None
    name = _ALIASES.get(value.lower(), value.lower())
    return ContractType(name) if name in _SCALARS else None
