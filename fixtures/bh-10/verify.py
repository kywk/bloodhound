"""Run only the public A–H replay and the local BH-10 measurements."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
import unittest

from benchmark import FIXTURE, ROOT, read_json, run, write_json

sys.path.insert(0, str(ROOT / "tests"))

from dogstack_replay import ADMIN_ENV


def main() -> int:
    if sys.platform not in ("darwin", "linux"):
        raise SystemExit("BH-10 的程序 RSS 量測支援 macOS 與 Linux。")
    if not os.environ.get(ADMIN_ENV):
        raise SystemExit(f"請設定 {ADMIN_ENV} 為本機 PostgreSQL 測試管理連線。")
    local = ROOT / "local"
    local.mkdir(mode=0o700, exist_ok=True)
    directory = Path(mkdtemp(prefix="bh-10-", dir=local))
    print(f"BH-10 公開重播輸出 {directory.relative_to(ROOT)}", flush=True)

    measurements, fixed = run(directory)
    write_json(directory / "measurements.json", measurements)
    java = subprocess.run(
        ["sh", str(FIXTURE / "verify.sh")], cwd=ROOT, env={**os.environ, "TMPDIR": str(directory)},
        capture_output=True, text=True, check=False,
    )
    (directory / "java-replay.txt").write_text(java.stdout + java.stderr, encoding="utf-8")

    os.environ["BLOODHOUND_BH10_OUTPUT"] = str(directory)
    from test_background import BackgroundReplayTests
    from test_field_types import FieldTypeReplayTests
    from test_web_report import EvidenceBoundaryTests

    loader = unittest.TestLoader()
    suite = unittest.TestSuite(
        loader.loadTestsFromTestCase(case) for case in (BackgroundReplayTests, EvidenceBoundaryTests, FieldTypeReplayTests)
    )
    verdict = unittest.TextTestRunner(verbosity=2).run(suite)
    write_json(directory / "replay.json", {
        **fixed,
        **{name: read_json(directory / f"{name}.json") for name in ("F", "G", "H")
           if (directory / f"{name}.json").exists()},
        "java_replay": java.stdout.splitlines(),
        "scoped_tests": {
            "count": verdict.testsRun, "errors": len(verdict.errors),
            "failures": len(verdict.failures), "skipped": len(verdict.skipped),
        },
    })

    comparisons = [fixed[name] for name in "ABCD"] + fixed["E"]
    for name in "ABCDE":
        rows = fixed[name] if name == "E" else [fixed[name]]
        print(f"{name} 路徑 {sum(len(row['actual']) for row in rows)}，"
              f"漏報 {sum(len(row['missing']) for row in rows)}，"
              f"未預期 {sum(len(row['unexpected']) for row in rows)}，"
              f"待確認 {sum(len(row['unknown']) for row in rows)}")
    passed = (
        verdict.wasSuccessful() and not verdict.skipped and java.returncode == 0
        and all(not row["missing"] and not row["unexpected"] for row in comparisons)
        and all(row["fixed_analysis_equal_with_model_off"] for row in fixed["E"])
    )
    if not passed:
        print("請參閱 replay.json 與 java-replay.txt。", file=sys.stderr)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
