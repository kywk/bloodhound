"""Measure the public Java fixture with a fresh subprocess for each phase."""

import hashlib
import json
import os
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from time import perf_counter_ns


ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "fixtures/bh-01"
COMMIT = "a" * 40
sys.path.insert(0, str(ROOT))

from bloodhound._java import _source_invocation
from bloodhound_report.demo import DEFAULTS


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _measure(command: list[str], output: Path, cwd: Path) -> tuple[dict, str]:
    with output.open("wb") as stdout, TemporaryFile(dir=output.parent) as stderr:
        start = perf_counter_ns()
        with subprocess.Popen(command, cwd=cwd, stdout=stdout, stderr=stderr) as child:
            _, status, usage = os.wait4(child.pid, 0)
            child.returncode = os.waitstatus_to_exitcode(status)
        elapsed = perf_counter_ns() - start
        stderr.seek(0)
        log = stderr.read().decode("utf-8")
    if child.returncode:
        raise RuntimeError(f"{command[0]} measurement failed\n{log}")
    # Darwin reports bytes and Linux reports KiB.
    peak_bytes = usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024)
    return {"wall_ms": elapsed / 1e6, "peak_rss_bytes": peak_bytes}, log


def _sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _version(command: list[str]) -> str:
    return subprocess.check_output(command, stderr=subprocess.STDOUT, text=True).strip()


def run(directory: Path) -> dict:
    from dogstack import snapshot as dogstack

    config_path = FIXTURE / "extract.json"
    config = read_json(config_path)
    command, files = _source_invocation(ROOT, config["sources"])
    model_path = directory / "source-model.json"
    with TemporaryDirectory(dir=directory) as scratch:
        launch, _ = _measure(
            command[:4] + ["--measure-launch"] + command[4:], directory / "java-launch.txt", Path(scratch),
        )
        parse, elapsed = _measure(
            command[:4] + ["--measure-parse"] + command[4:], model_path, Path(scratch),
        )
    parse["parse_and_attribute_ms"] = int(elapsed.splitlines()[-1]) / 1e6
    model = read_json(model_path)
    model["files"] = files
    write_json(model_path, model)

    phases = {"java_launch": launch, "java_parse": parse}
    for phase, output in (
        ("python_evidence", "snapshots.json"),
        ("python_query", "multi-hop.json"),
        ("python_report_evidence", "report-evidence.json"),
    ):
        result, elapsed = _measure(
            [sys.executable, "-B", __file__, phase, str(directory)], directory / output, ROOT,
        )
        result["phase_ms"] = int(elapsed.splitlines()[-1]) / 1e6
        phases[phase] = result

    snapshots = read_json(directory / "snapshots.json")
    dogstack_module = Path(dogstack.__file__).resolve()
    return {
        "environment": {
            "platform": platform.platform(),
            "python": sys.version.splitlines()[0],
            "sqlite": sqlite3.sqlite_version,
            "java": _version(["java", "-version"]),
            "javac": _version(["javac", "-version"]),
            "dogstack_schema": 1,
            "dogstack_schema_digest": _sha256(dogstack_module.with_name("snapshot-v1.schema.json")),
            "dogstack_module_digest": _sha256(dogstack_module),
            "extractor": snapshots["catalog@1.0.0"]["extractor"],
        },
        "inputs": {
            "java_sha256": {file: _sha256(ROOT / file) for file in (
                Path(command[3]).relative_to(ROOT).as_posix(), *files,
            )},
            "extraction_config": _sha256(config_path),
            "snapshot_commit": COMMIT,
            "snapshot_digests": {key: value["content_digest"] if value else None
                                 for key, value in snapshots.items()},
            "query": read_json(directory / "multi-hop.json")["change"],
            "query_scope": [row["id"] for row in read_json(directory / "multi-hop.json")["snapshots"]],
        },
        "samples": phases,
    }


def _phase(phase: str, directory: Path):
    if phase == "python_evidence":
        from bloodhound.extractor import _build_java_snapshots, _check_configuration, validate_java_bindings

        config = read_json(FIXTURE / "extract.json")
        _check_configuration(config)
        validate_java_bindings(config)
        model = read_json(directory / "source-model.json")
        started = perf_counter_ns()
        result = _build_java_snapshots(config, config["snapshots"], commit=COMMIT, model=model)
        result["archive@1.0.0"] = None
    elif phase == "python_query":
        from bloodhound.analysis import analyze
        from bloodhound_report.adapter import SnapshotAdapter
        from bloodhound_report.investigation import Investigation

        snapshots = read_json(directory / "snapshots.json")
        query = Investigation.from_form({
            **DEFAULTS, "snapshots": DEFAULTS["snapshots"] + ", entry@1.0.0, relay@2.0.0",
        })
        adapter = SnapshotAdapter(snapshots, analyze)
        started = perf_counter_ns()
        result = adapter.analyze(query.selection, query.change)
    elif phase == "python_report_evidence":
        from bloodhound_report.evidence import ExcerptGrants
        from bloodhound_report.explanation import evidence_packet
        from bloodhound_report.report import Report

        analysis = read_json(directory / "multi-hop.json")
        files = {
            file.relative_to(ROOT).as_posix(): file.read_text(encoding="utf-8").splitlines()
            for file in (FIXTURE / "src").rglob("*.java")
        }
        started = perf_counter_ns()
        report = Report(analysis)
        grants = ExcerptGrants({
            ref: files[ref.file][ref.line - 1] for path in report.paths.values() for ref in path.evidence
            if ref.file in files and ref.line and ref.versioned
        })
        result = [evidence_packet(path, analysis["change"], grants) for path in report.paths.values()]
    else:
        raise ValueError(f"Unknown phase {phase}")
    print(perf_counter_ns() - started, file=sys.stderr)
    print(json.dumps(result))


if __name__ == "__main__":
    _phase(sys.argv[1], Path(sys.argv[2]))
