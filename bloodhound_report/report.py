"""Keep row identity and source references while preparing the engine's report."""

from collections import Counter
from dataclasses import dataclass

from .evidence import EvidenceRef, digest


STATUSES = {"affected": "有影響", "excluded": "已排除", "unknown": "待確認"}


@dataclass(frozen=True)
class ReportPath:
    id: str
    row: dict
    hop_sources: tuple[tuple[EvidenceRef, ...], ...]
    gap_source: EvidenceRef | None

    @property
    def evidence(self) -> tuple[EvidenceRef, ...]:
        refs = [ref for hop in self.hop_sources for ref in hop]
        if self.gap_source:
            refs.append(self.gap_source)
        return tuple(dict.fromkeys(refs))


class Report:
    def __init__(self, analysis: dict):
        self.analysis = analysis
        self.resolution = analysis["resolution"]
        self.snapshots = {row["id"]: row for row in analysis["snapshots"]}
        self.coverage = analysis["coverage_gaps"]
        self.truncated = analysis.get("limits", {}).get("truncated", False)
        self.counts = Counter()
        self.paths = {}
        self.groups = {}
        self.labels = {}
        operation = self.resolution.get("operation")
        if operation:
            self.labels[(analysis["change"]["providerSnapshot"], operation["id"])] = (
                operation_label(operation)
            )
        investigation = digest([analysis["change"], analysis["snapshots"]])
        for index, row in enumerate(analysis["results"]):
            path = ReportPath(
                "path-" + digest([investigation, index, row]),
                row,
                tuple(
                    tuple(
                        self.source(hop["to"]["snapshot"], source) for source in hop["evidence"]
                    )
                    for hop in row["hops"]
                ),
                self.gap_source(row["gap"]) if "gap" in row else None,
            )
            group = (row["snapshot"], row["operation"])
            self.paths[path.id] = path
            self.groups.setdefault(group, []).append(path)
            if row.get("operation_label"):
                self.labels[group] = row["operation_label"]
            self.counts[row["status"]] += 1

    def source(self, snapshot: str, evidence: dict) -> EvidenceRef:
        return EvidenceRef.at(self.snapshots[evidence.get("snapshot", snapshot)], evidence)

    def gap_source(self, gap: dict) -> EvidenceRef | None:
        evidence = gap.get("evidence")
        return self.source(gap["snapshot"], evidence) if evidence else None


def operation_label(operation: dict) -> str:
    if operation["protocol"] == "http":
        return f"{operation['method']} {operation['route']}"
    return operation["name"]
