"""Load the existing public BH-01 replay through the Java extractor."""

import json
from pathlib import Path

from .adapter import DeploymentScope


DEFAULTS = {
    "provider": "catalog@1.0.0",
    "protocol": "http",
    "operation": "GET /catalog/v1/items/{itemId}",
    "version": "v1",
    "kind": "remove",
    "direction": "response",
    "field": "location",
    "scope": "snapshots",
    "snapshots": ", ".join((
        "catalog@1.0.0", "summary@1.0.0", "search@1.0.0", "title@1.0.0", "dynamic@1.0.0",
    )),
}


def load_demo() -> tuple[dict, tuple[DeploymentScope, ...]]:
    from bloodhound import extractor

    root = Path(extractor.__file__).resolve().parents[1]
    fixtures = root / "fixtures" / "bh-01"
    config = json.loads((fixtures / "extract.json").read_text(encoding="utf-8"))
    case_e = json.loads((fixtures / "case-e.json").read_text(encoding="utf-8"))
    snapshots = extractor.extract_java_snapshots(
        root, config, config["snapshots"], commit="a" * 40,
    )
    common = []
    for item in case_e["commonSnapshots"]:
        common.append(item["id"])
        if not item["indexed"]:
            snapshots[item["id"]] = None
    parallel = DeploymentScope.from_json({
        "environment": "demo-parallel",
        "from": "2026-11-01T00:00:00+08:00",
        "snapshots": [*common, *case_e["summarySelections"][-1]],
    })
    return snapshots, (parallel,)
