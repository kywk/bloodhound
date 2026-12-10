"""Send only the chosen path's authorized excerpts to a configured model."""

from dataclasses import dataclass
import json
import subprocess
from typing import Protocol

from .evidence import ExcerptGrants
from .report import ReportPath


class Model(Protocol):
    def complete(self, packet: dict) -> object:
        """Return a structured explanation with evidence IDs drawn from the packet."""


class CommandModel:
    """Run a deployment-configured JSON stdin/stdout inference command."""

    def __init__(self, argv: list[str], timeout: float):
        self.argv = argv
        self.timeout = timeout

    def complete(self, packet: dict) -> object:
        result = subprocess.run(
            self.argv,
            input=json.dumps(packet),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="utf-8",
            timeout=self.timeout,
            check=True,
        )
        if len(result.stdout) > 16384:
            return None
        try:
            return json.loads(result.stdout)
        except (ValueError, RecursionError):
            return None


@dataclass(frozen=True)
class Claim:
    text: str
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class Explanation:
    status: str
    explanation: Claim | None = None
    verification: tuple[Claim, ...] = ()


def explain(
    path: ReportPath, change: dict, grants: ExcerptGrants, model: Model | None,
) -> Explanation:
    if model is None:
        return Explanation("disabled")
    packet = evidence_packet(path, change, grants)
    if not packet["evidence"]:
        return Explanation("no_evidence")
    try:
        reply = model.complete(packet)
    except Exception:
        # A provider failure must leave the deterministic report available.
        return Explanation("unavailable")
    return validate_reply(reply, packet)


def evidence_packet(path: ReportPath, change: dict, grants: ExcerptGrants) -> dict:
    evidence = []
    for ref in path.evidence:
        excerpt = grants.read(ref)
        if excerpt:
            evidence.append({"id": ref.id, "excerpt": excerpt})
        if len(evidence) == 8:
            break
    return {
        "path": {"id": path.id, "status": path.row["status"]},
        "change": {
            name: change[name] for name in ("kind", "direction", "field", "value", "new_type") if name in change
        },
        "evidence": evidence,
    }


def validate_reply(reply: object, packet: dict) -> Explanation:
    allowed = {item["id"] for item in packet["evidence"]}
    if (not isinstance(reply, dict) or set(reply) != {"explanation", "verification"}
            or not isinstance(reply["verification"], list)
            or not 1 <= len(reply["verification"]) <= 5):
        return Explanation("invalid")
    explanation = _claim(reply["explanation"], allowed)
    verification = tuple(_claim(claim, allowed) for claim in reply["verification"])
    if explanation is None or any(claim is None for claim in verification):
        return Explanation("invalid")
    return Explanation("ready", explanation, verification)


def _claim(value: object, allowed: set[str]) -> Claim | None:
    if not isinstance(value, dict) or set(value) != {"text", "evidence_ids"}:
        return None
    text, ids = value["text"], value["evidence_ids"]
    if (not isinstance(text, str) or not 0 < len(text.strip()) <= 1200
            or not isinstance(ids, list) or not 1 <= len(ids) <= len(allowed)
            or any(not isinstance(ref, str) or ref not in allowed for ref in ids)):
        return None
    return Claim(text.strip(), tuple(dict.fromkeys(ids)))
