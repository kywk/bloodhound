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
from bloodhound_report.demo import DEFAULTS, demo_commit


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _measure(command: list[str], output: Path, cwd: Path, *, env=None) -> tuple[dict, str]:
    with output.open("wb") as stdout, TemporaryFile(dir=output.parent) as stderr:
        start = perf_counter_ns()
        with subprocess.Popen(command, cwd=cwd, stdout=stdout, stderr=stderr, env=env) as child:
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


def run(directory: Path) -> tuple[dict, dict]:
    from dogstack import snapshot as dogstack
    from dogstack_replay import public_database
    from fixed import replay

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

    def phase(name, output, *, env=None):
        result, elapsed = _measure(
            [sys.executable, "-B", __file__, name, str(directory)], directory / output, ROOT, env=env,
        )
        result["phase_ms"] = int(elapsed.splitlines()[-1]) / 1e6
        phases[name] = result

    phase("python_evidence", "snapshots.json")
    snapshots = read_json(directory / "snapshots.json")
    with public_database(snapshots) as (adapter, refs, _, admin, _):
        postgres = admin.info.server_version
        phase("python_query", "multi-hop.json", env={**os.environ, "BLOODHOUND_DEMO_DSN": adapter.dsn})
        phase("python_report_evidence", "report-evidence.json")
        cases = replay(directory, adapter)
    dogstack_module = Path(dogstack.__file__).resolve()
    return {
        "environment": {
            "platform": platform.platform(),
            "python": sys.version.splitlines()[0],
            "sqlite": sqlite3.sqlite_version,
            "java": _version(["java", "-version"]),
            "javac": _version(["javac", "-version"]),
            "postgresql": postgres,
            "dogstack_schema": 2,
            "dogstack_schema_digest": _sha256(dogstack_module.with_name("snapshot-v2.schema.json")),
            "dogstack_module_digest": _sha256(dogstack_module),
            "extractor": snapshots["catalog@1.0.0"]["extractor"],
        },
        "inputs": {
            "java_sha256": {file: _sha256(ROOT / file) for file in (
                Path(command[3]).relative_to(ROOT).as_posix(), *files,
            )},
            "extraction_config": _sha256(config_path),
            "snapshot_commits": {key: ref.commit for key, ref in refs.items()},
            "snapshot_digests": {key: ref.content_digest for key, ref in refs.items()},
            "query": read_json(directory / "multi-hop.json")["change"],
            "query_scope": [row["id"] for row in read_json(directory / "multi-hop.json")["snapshots"]],
        },
        "samples": phases,
    }, cases


def _phase(phase: str, directory: Path):
    if phase == "python_evidence":
        from bloodhound.extractor import _build_java_snapshots, _check_configuration, validate_java_bindings

        config = read_json(FIXTURE / "extract.json")
        _check_configuration(config)
        validate_java_bindings(config)
        model = read_json(directory / "source-model.json")
        started = perf_counter_ns()
        result = _build_java_snapshots(config, config["snapshots"], commit=COMMIT, model=model)
        for handle, snapshot in result.items():
            snapshot["commit"] = demo_commit(handle)
    elif phase == "python_query":
        from bloodhound_report.demo import demo_adapter
        from bloodhound_report.investigation import Investigation

        query = Investigation.from_form({
            **DEFAULTS, "snapshots": DEFAULTS["snapshots"] + ", entry@1.0.0, relay@2.0.0",
        })
        adapter = demo_adapter(os.environ["BLOODHOUND_DEMO_DSN"])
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
