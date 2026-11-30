"""Translate a web investigation to the existing Bloodhound analysis contract."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Protocol

from .access import SnapshotVersion
from .report import operation_label


class InvestigationError(ValueError):
    """The reader needs to change their input before the investigation can run."""


def parse_instant(value: str) -> datetime:
    try:
        instant = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError:
        instant = None
    if instant is None or instant.utcoffset() is None:
        raise InvestigationError("請使用含時區的日期時間，例如 2026-11-30T16:00:00+08:00。")
    return instant


@dataclass(frozen=True)
class Selection:
    snapshots: tuple[str, ...] = ()
    environment: str = ""
    at: datetime | None = None


class AnalysisAdapter(Protocol):
    def analyze(self, selection: Selection, change: dict) -> dict:
        """Return the deterministic Bloodhound analysis report for readable snapshots."""


@dataclass(frozen=True)
class DeploymentScope:
    environment: str
    start: datetime
    end: datetime | None
    snapshots: tuple[str, ...]

    @classmethod
    def from_json(cls, record: dict) -> "DeploymentScope":
        start = parse_instant(record["from"])
        end = parse_instant(record["until"]) if record.get("until") else None
        environment = record["environment"]
        snapshots = record["snapshots"]
        if (not isinstance(environment, str) or not environment.strip()
                or (end is not None and start >= end) or not isinstance(snapshots, list)
                or not snapshots or any(not isinstance(handle, str) or not handle for handle in snapshots)):
            raise ValueError("部署範圍須有環境名稱、有效的時間區間及快照清單。")
        return cls(environment.strip(), start, end, tuple(snapshots))

    def contains(self, environment: str, instant: datetime) -> bool:
        return self.environment == environment and self.start <= instant and (
            self.end is None or instant < self.end
        )


def load_catalog(path: Path) -> dict[str, dict | None]:
    """Load the same handle-to-file manifest used by the analysis CLI."""
    from dogstack.snapshot import read_json

    references = read_json(path)
    if not isinstance(references, dict) or any(
        not isinstance(ref, str) or not ref for ref in references.values() if ref is not None
    ):
        raise ValueError("快照範圍須將識別碼對應到快照 JSON 路徑或 null。")
    return {
        handle: read_json(path.parent / ref) if ref is not None else None
        for handle, ref in references.items()
    }


class SnapshotAdapter:
    """Select from a reader's catalog and delegate all impact judgments to BH-03/05."""

    def __init__(
        self,
        snapshots: Mapping[str, dict | None],
        engine: Callable[[Mapping[str, dict | None], dict], dict],
        deployments: tuple[DeploymentScope, ...] = (),
    ):
        if any(not isinstance(handle, str) or not handle for handle in snapshots) or any(
            value is not None and not isinstance(value, dict) for value in snapshots.values()
        ):
            raise ValueError("快照目錄須為快照識別碼對應 Dogstack JSON 或 null 的物件。")
        if any(handle not in snapshots for scope in deployments for handle in scope.snapshots):
            raise ValueError("部署範圍包含快照目錄未列出的識別碼。")
        self.snapshots = dict(snapshots)
        self.engine = engine
        self.deployments = deployments

    def restrict(self, readable: frozenset[SnapshotVersion]) -> "SnapshotAdapter":
        snapshots = {
            name: snapshot for name, snapshot in self.snapshots.items()
            if SnapshotVersion.of(name, snapshot) in readable
        }
        deployments = tuple(
            replace(scope, snapshots=tuple(name for name in scope.snapshots if name in snapshots))
            for scope in self.deployments
        )
        return SnapshotAdapter(snapshots, self.engine, deployments)

    def analyze(self, selection: Selection, change: dict) -> dict:
        handles = selection.snapshots
        if selection.at is not None:
            handles = tuple(
                snapshot
                for deployment in self.deployments
                if deployment.contains(selection.environment, selection.at)
                for snapshot in deployment.snapshots
            )
            if not handles:
                raise InvestigationError("此環境與時間沒有可用的部署快照範圍。")
        if any(handle not in self.snapshots for handle in handles):
            raise InvestigationError("所選範圍包含不在可讀目錄內的快照。")
        provider = change["providerSnapshot"]
        if provider not in handles:
            raise InvestigationError("快照範圍須包含提供端快照。")
        scope = {handle: self.snapshots[handle] for handle in handles}

        # The engine owns operation resolution. The protocol check also works with
        # engine versions that only resolve by wire name, ID and API version.
        report = self.engine(scope, change)
        resolution = report["resolution"]
        protocol = change["protocol"]
        if resolution["status"] == "ambiguous":
            candidates = [op for op in resolution["candidates"] if op["protocol"] == protocol]
            if len(candidates) > 1:
                return {**report, "resolution": {**resolution, "candidates": candidates}}
        elif (resolution["status"] == "resolved" and
              resolution["operation"]["protocol"] != protocol):
            # Another protocol's operation ID can shadow the intended wire name.
            candidates = self._matching_wire_names(scope[provider], change)
        else:
            return report
        if len(candidates) == 1:
            return self.engine(scope, {**change, "operation": candidates[0]["id"]})
        return self._without_operation(report, candidates)

    @staticmethod
    def _matching_wire_names(snapshot: dict, change: dict) -> list[dict]:
        return sorted(
            (
                op for op in snapshot["operations"]
                if op["provider"] == snapshot["service"]
                and op["protocol"] == change["protocol"]
                and ("version" not in change or op.get("version") == change["version"])
                and operation_label(op) == change["operation"]
            ),
            key=lambda op: op["id"],
        )

    @staticmethod
    def _without_operation(report: dict, candidates: list[dict]) -> dict:
        resolution = (
            {"status": "ambiguous", "candidates": candidates}
            if candidates else {"status": "not_found"}
        )
        return {
            **report,
            "resolution": resolution,
            "results": [
                row for row in report["results"]
                if row.get("stop") == "coverage_gap" and not row.get("hops")
            ],
            "limits": {**report.get("limits", {}), "truncated": False},
        }
