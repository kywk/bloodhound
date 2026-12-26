"""Offline checks of deployment boundaries. No actual service or database needed."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("ci", "docs/examples/ci", "adapters")]
import release
import ci_evidence


class CI(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def package(self, commit):
        dist = self.base / commit
        for name in (release.BINARY, *release.FILES):
            path = dist / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
        manifest = {"commit": commit, "sha256": release.inventory(dist)}
        (dist / "release.json").write_text(json.dumps(manifest))
        return dist

    def test_preflight_is_read_only(self):
        commit = "a" * 40
        dist = self.package(commit)
        site = self.base / "site"
        hook = self.base / "activate"
        hook.write_text('#!/bin/sh\ntouch "$BH_RELEASE_ROOT.called"\n')
        hook.chmod(0o700)
        env = dict(os.environ, BH_RELEASE_ROOT=str(site), BH_ACTIVATE=str(hook))
        subprocess.run([sys.executable, "-B", release.__file__, "preflight", dist, commit],
                       env=env, check=True)
        self.assertFalse(site.exists())
        self.assertFalse((self.base / "site.called").exists())
        with self.assertRaises(ValueError):
            release.preflight(dist, commit, site, self.base)
        site.mkdir()
        (site / "releases").symlink_to(self.base)
        with self.assertRaises(ValueError):
            release.preflight(dist, commit, site, hook)

    def test_preflight_rejects_same_commit_with_different_contents(self):
        site = self.base / "site"
        hook = self.base / "activate"
        hook.touch(mode=0o700)
        dist = self.package("good")
        target = site / "releases/good"
        target.parent.mkdir(parents=True)
        dist.rename(target)
        (target / release.BINARY).chmod(0o755)
        (site / "current").symlink_to(target)
        incoming = self.package("good")
        (incoming / release.BINARY).write_text("other build")
        (incoming / "release.json").write_text(json.dumps({
            "commit": "good", "sha256": release.inventory(incoming)}))
        with self.assertRaisesRegex(ValueError, "differs"):
            release.deploy(incoming, "good", site, hook)
        self.assertEqual((site / "current").resolve(), target)

    def test_activation_and_rollback(self):
        site, hook = self.base / "site", self.base / "activate"
        hook.write_text('#!/bin/sh\nset -eu\ntest "$(readlink "$BH_SITE/current")" = "$1"\n'
                        'test -x "$1/bloodhound"\nbasename "$1" >> "$BH_SITE/log"\n'
                        'test "$(basename "$1")" != "bad"\n')
        hook.chmod(0o700)
        from unittest.mock import patch
        good = self.package("good")
        bad = self.package("bad")
        with patch.dict(os.environ, BH_SITE=str(site)):
            release.deploy(good, "good", site, hook)
            release.deploy(good, "good", site, hook)
            with self.assertRaises(subprocess.CalledProcessError):
                release.deploy(bad, "bad", site, hook)
        self.assertEqual((site / "current").resolve(), site / "releases/good")
        self.assertEqual((site / "log").read_text().splitlines(), ["good", "good", "bad", "good"])
        with self.assertRaises(ValueError):
            release.deploy(good, "different", site, hook)
        (good / release.BINARY).write_text("modified")
        with self.assertRaises(ValueError):
            release.deploy(good, "good", site, hook)

    def test_selection_rejects_mixed_runs(self):
        ref = SimpleNamespace(commit="a" * 40, service="orders")
        site = {"bundle_root": self.base}
        version = self.base / ref.service / ref.commit
        for name in ("1", "2"):
            (version / name).mkdir(parents=True)
            (version / name / "manifest.json").write_text(name)
        with self.assertRaises(ValueError):
            ci_evidence.directory(site, ref)
        for run in ("../1", "2"):
            (version / "published.json").write_text(json.dumps({"run": run, "manifest_sha256": "wrong"}))
            with self.assertRaises(ValueError):
                ci_evidence.directory(site, ref)

    def test_systemd_hook_probes_only_after_restart(self):
        binary = self.base / "bloodhound"
        binary.touch(mode=0o700)
        for name, command in {
            "systemctl": 'test "$*" = "restart bloodhound.service" && touch "$RUN/restarted"',
            "curl": 'test -f "$RUN/restarted" && echo 200',
        }.items():
            path = self.base / name
            path.write_text("#!/bin/sh\n" + command + "\n")
            path.chmod(0o700)
        probe = self.base / "probe"
        probe.touch(mode=0o600)
        env = {"PATH": str(self.base) + os.pathsep + os.environ["PATH"],
               "RUN": str(self.base), "BH_PROBE_CONFIG": str(probe)}
        subprocess.run(["sh", ROOT / "ci/activate-systemd.sh", self.base], env=env, check=True)
        self.assertTrue((self.base / "restarted").is_file())
        (self.base / "curl").write_text("#!/bin/sh\necho 200\nexit 18\n")
        sleep = self.base / "sleep"
        sleep.write_text("#!/bin/sh\nexit 0\n")
        sleep.chmod(0o700)
        with self.assertRaises(subprocess.CalledProcessError):
            subprocess.run(["sh", ROOT / "ci/activate-systemd.sh", self.base], env=env,
                           check=True, capture_output=True)

    def test_fail_closed_job_scope(self):
        for job, service in (("index", "../other"), ("propose", "demo"), ("record", "demo")):
            proc = subprocess.run([sys.executable, "-B", ROOT / "docs/examples/ci/pipeline.py", job],
                                  env={"RAGGLE_SERVICE": service, "CI_PIPELINE_SOURCE": "schedule",
                                       "CI_COMMIT_REF_PROTECTED": "false"}, capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("configuration error", proc.stderr)
