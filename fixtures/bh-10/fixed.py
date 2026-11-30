"""Compare deterministic path citations with the BH-01 manual annotations."""

from pathlib import Path

from benchmark import FIXTURE, read_json
from bloodhound.analysis import analyze
from bloodhound_report.report import Report


def expected(snapshot, status, *sources, field=None, stop=None):
    return {"snapshot": snapshot, "status": status, "sources": list(sources), "field": field, "stop": stop}


CATALOG = "catalog@1.0.0"
SUMMARY = expected("summary@1.0.0", "affected", "SummaryService.java:15", "SummaryService.java:16",
                   field=["region"], stop="consumer_output")
SEARCH = expected("search@1.0.0", "affected", "SearchService.java:20", "SearchService.java:22",
                  field=["query", "location"], stop="request_sink")
TITLE = expected("title@1.0.0", "excluded", "TitleService.java:18")
DYNAMIC = expected("dynamic@1.0.0", "unknown", "DynamicFieldService.java:14")
RELAY = expected("relay@2.0.0", "affected", "CallbackRelayService.java:17",
                 field=["item", "location"], stop="consumer_output")
C_EXPECTED = [
    SUMMARY, SEARCH, TITLE, DYNAMIC, RELAY,
    expected("entry@1.0.0", "affected", "SummaryService.java:15", "EntryService.java:14",
             field=["region"]),
    expected("entry@1.0.0", "affected", "CallbackRelayService.java:17", "EntryService.java:16",
             field=["item", "location"]),
    expected("relay@2.0.0", "affected", "CallbackRelayService.java:15",
             field=["item", "location"], stop="cycle"),
    expected("relay@2.0.0", "excluded", "EntryService.java:14", "CallbackRelayService.java:15",
             stop="unrelated_projection"),
]


def _paths(analysis):
    for path in Report(analysis).paths.values():
        row = path.row
        last = row["hops"][-1] if row["hops"] else {}
        yield {
            "path_id": path.id, "snapshot": row["snapshot"], "operation": row["operation"],
            "status": row["status"], "stop": row["stop"], "reason": row["reason"],
            "field": last.get("sink", last.get("to", {})).get("path"),
            "citations": [
                {
                    "id": ref.id, "snapshot": ref.snapshot, "content_digest": ref.content_digest,
                    "source": f"{Path(ref.file).name}:{ref.line}", "file": ref.file,
                }
                for ref in path.evidence
            ],
        }


def _compare(analysis, annotations):
    paths = list(_paths(analysis))
    unmatched = paths.copy()
    missing = []
    for target in annotations:
        for actual in unmatched:
            if (
                actual["snapshot"] == target["snapshot"] and actual["status"] == target["status"]
                and (target["field"] is None or actual["field"] == target["field"])
                and (target["stop"] is None or actual["stop"] == target["stop"])
                and set(target["sources"]) <= {citation["source"] for citation in actual["citations"]}
            ):
                unmatched.remove(actual)
                break
        else:
            missing.append(target)
    return {
        "expected": annotations, "actual": paths,
        "missing": missing, "unexpected": unmatched,
        "unknown": [row["path_id"] for row in paths if row["status"] == "unknown"],
    }


def replay(directory):
    snapshots = read_json(directory / "snapshots.json")
    case_e = read_json(FIXTURE / "case-e.json")
    change = case_e["change"]

    def case(input_change, annotations, *, model=False):
        scope = {name: snapshots[name] for name in (CATALOG, *(item["snapshot"] for item in annotations))}
        return analyze(scope, input_change, model_available=model)

    a = [SUMMARY, SEARCH]
    b = [*a, TITLE, DYNAMIC]
    d = [expected("sdk-title@1.0.0", "affected", "StrictCatalogSdk.java:25", stop="strict_parser")]
    d_change = {
        **change, "field": "availability", "kind": "add_enum_value", "value": "BACKORDERED",
        "example_response": {
            "id": "lantern-1", "title": "Paper Lantern", "location": "North Pier", "availability": "BACKORDERED",
        },
    }
    measured = read_json(directory / "multi-hop.json")
    parser_report = case(d_change, d)
    records = {
        "A": _compare(case(change, a), a),
        "B": _compare(case(change, b), b),
        "C": _compare(measured, C_EXPECTED),
        "D": _compare(parser_report, d),
    }
    records["D"]["replay"] = parser_report["results"][0].get("replay")
    version_annotations = {
        "summary@1.0.0": SUMMARY,
        "summary@2.0.0": expected("summary@2.0.0", "excluded", "SummaryServiceV2.java:14"),
    }
    records["E"] = []
    for selection in case_e["summarySelections"]:
        annotations = [
            *(version_annotations[name] for name in selection),
            expected("sdk-proxy@1.0.0", "unknown", "UnmappedSdkService.java:17"),
            expected("archive@1.0.0", "unknown"),
        ]
        offline = case(change, annotations)
        online = case(change, annotations, model=True)
        comparison = _compare(offline, annotations)
        comparison["selection"] = selection
        comparison["fixed_analysis_equal_with_model_off"] = {
            key: value for key, value in online.items() if key != "model"
        } == {key: value for key, value in offline.items() if key != "model"}
        records["E"].append(comparison)
    return records
