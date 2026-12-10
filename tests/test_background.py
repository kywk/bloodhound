"""Replay the report entry point against a synthetic Corgi HTTP v1 transport."""

from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
import hashlib
from http.client import HTTPResponse
from io import BytesIO
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import time
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit

from bloodhound_report.access import FileAccess, Reader, load_tenants
from bloodhound.knowledge import PURPOSE
from bloodhound_report.adapter import DogstackAdapter
from bloodhound_report.background import Background, ResultDirectory, result_metadata
from bloodhound_report.demo import DEFAULTS, demo_grant, demo_versions
from bloodhound_report.gateway import GatewayClient, GatewayError
from bloodhound_report.investigation import Investigation
from bloodhound_report.job_store import JobStore
from bloodhound_report.report import Report
from bloodhound_report.server import ReportApplication, ReportHandler
from dogstack_replay import ADMIN_ENV, DATASET, add_consumer, database, import_snapshots, public_snapshots


ROOT = Path(__file__).resolve().parents[1]
GATEWAY = "https://gateway.example.invalid/corgi"
URL_HOST = "127.0.0.1:8765"
AGENT = "bloodhound-explain-v1"
def workspace(project):
    return f"qa-{project[-1]}"


CATALOG, SUMMARY, NEW_SUMMARY, SEARCH = "catalog@1.0.0", "summary@1.0.0", "summary@2.0.0", "search@1.0.0"
QUERY = {**DEFAULTS, "snapshots": f"{CATALOG}, {SUMMARY}"}
TOKENS = {name: f"synthetic-host-{name}" for name in ("a", "b", "other", "ci")}
PROJECTS = {"synthetic-project-a-key": "test-project-a", "synthetic-project-b-key": "test-project-b"}
EXPLANATION = "合成判讀指出 location 如何影響 region。"


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class MemorySocket:
    def __init__(self, data):
        self.reader = BytesIO(data)
        self.writer = BytesIO()

    def makefile(self, mode, *args):
        return self.reader

    def settimeout(self, seconds):
        pass

    def sendall(self, data):
        self.writer.write(data)


class SyntheticGateway:
    def __init__(self):
        self.calls = []
        self.posts = []
        self.receipts = {}
        self.tasks = {}
        self.lose_next_receipt = False
        self.reject = False

    def open(self, request, *, timeout):
        url = urlsplit(request.full_url)
        headers = {key.lower(): value for key, value in request.header_items()}
        method = request.get_method()
        project = PROJECTS[headers["authorization"].removeprefix("Bearer ")]
        user = headers["x-gateway-user-id"]
        current_workspace = workspace(project)
        assert url.scheme == "https" and url.netloc == "gateway.example.invalid"
        self.calls.append((method, url.path, project, user))
        if method == "GET" and url.path == "/corgi/v1/agents":
            assert parse_qs(url.query) == {"workspace_id": [current_workspace]}
            return self._reply(200, {"agents": [{"id": AGENT, "name": "Synthetic Bloodhound"}]})
        if method == "POST" and url.path == "/corgi/v1/tasks":
            assert headers["content-type"] == "application/json" and not url.query
            body = json.loads(request.data)
            assert set(body) == {"workspace_id", "agent_id", "input", "idempotency_key"}
            assert body["workspace_id"] == current_workspace and body["agent_id"] == AGENT
            self.posts.append(request.data)
            if self.reject:
                self._error(request, 403, "policy_denied")
            key = project, body["idempotency_key"]
            if key in self.receipts:
                previous_user, previous_body, task_id = self.receipts[key]
                if (user, body) != (previous_user, previous_body):
                    self._error(request, 409, "idempotency_conflict")
            else:
                task_id = f"task-{len(self.tasks) + 1}"
                self.receipts[key] = user, body, task_id
                self.tasks[task_id] = {
                    "task_id": task_id, "project_id": project, "workspace_id": current_workspace, "user_id": user,
                    "agent_id": AGENT, "status": "queued", "capability": "bloodhound.explain",
                    "policy_version": 1, "created_at": "2026-11-30T00:00:00Z",
                    "updated_at": "2026-11-30T00:00:00Z",
                }
            if self.lose_next_receipt:
                self.lose_next_receipt = False
                raise TimeoutError("synthetic lost receipt after acceptance")
            return self._reply(202, {"task_id": task_id})
        if method == "GET" and url.path.startswith("/corgi/v1/tasks/"):
            task = self.tasks.get(url.path.rsplit("/", 1)[-1])
            if task is None or (task["project_id"], task["user_id"]) != (project, user):
                self._error(request, 404, "not_found")
            return self._reply(200, task)
        raise AssertionError(f"Unexpected synthetic Gateway request: {method} {url.path}")

    @staticmethod
    def _reply(status, value):
        response = BytesIO(json.dumps(value).encode())
        response.status = status
        return response

    @staticmethod
    def _error(request, status, code):
        body = {"error": {"code": code, "message": "Private response detail"}}
        raise HTTPError(request.full_url, status, code, {}, BytesIO(json.dumps(body).encode()))


@skipUnless(os.environ.get(ADMIN_ENV), f"請設定 {ADMIN_ENV}")
class BackgroundReplayTests(TestCase):
    @classmethod
    def setUpClass(cls):
        output_path = os.environ.get("BLOODHOUND_BH10_OUTPUT")
        cls.output = Path(output_path) if output_path else None
        cls.snapshots = public_snapshots()

    def setUp(self):
        local = ROOT / "local"
        local.mkdir(mode=0o700, exist_ok=True)
        self.directory = Path(self.enterContext(TemporaryDirectory(dir=self.output or local)))
        self.gateway = SyntheticGateway()
        self.clock = time()
        self.reader = Reader("tenant-a", "reviewer")
        self.database = self.directory / "jobs.sqlite3"
        self.results = ResultDirectory(self.directory / "results")
        self.admin, role = self.enterContext(database())
        for dataset in (DATASET, "demo-a", "demo-b"):
            self.admin.execute("INSERT INTO dataset VALUES (%s, 'demo-owner')", (dataset,))
        dsns = {}
        for suffix in ("a", "b"):
            dsns[suffix] = add_consumer(
                self.admin, role, consumer=f"tenant-{suffix}", project=f"test-project-{suffix}", workspace=workspace(suffix),
            )
            self.admin.execute("INSERT INTO dataset_reader VALUES (%s, %s, %s)",
                               (f"demo-{suffix}", f"tenant-{suffix}", PURPOSE))
        import_snapshots(self.admin, role, {
            key: self.snapshots[key] for key in (CATALOG, SUMMARY, NEW_SUMMARY, SEARCH, "index@1.0.0")
        }, datasets={"summary": "demo-a", "search": "demo-b"})
        self.adapter = DogstackAdapter(versions=demo_versions())
        self.policy = {"readers": []}
        for token, tenant, user, kind in (
            ("a", "a", "reviewer", "manual"),
            ("b", "b", "reviewer", "manual"),
            ("other", "a", "second-reviewer", "manual"),
            ("ci", "a", "ci-pending", "ci"),
        ):
            self.policy["readers"].append({
                "tenant_id": f"tenant-{tenant}", "kind": kind,
                "grant": demo_grant(user=user, project=f"test-project-{tenant}", workspace=workspace(tenant)),
                "token_sha256": hashlib.sha256(TOKENS[token].encode()).hexdigest(),
                "grants": "synthetic-grants.json",
            })
        self.access_path = self.directory / "access.json"
        write_json(self.access_path, self.policy)

        config = {
            f"tenant-{suffix}": {
                "project_id": f"test-project-{suffix}", "workspace_id": workspace(suffix), "agent_id": AGENT,
                "agent_revision": 1, "assignment_revision": 1, "skill_id": "bloodhound.explain",
                "skill_version": "1.0.0", "ci_user_id": None, "project_key_env": f"BH10_KEY_{suffix.upper()}",
                "dogstack_consumer": f"tenant-{suffix}", "dogstack_dsn_env": f"BH10_DSN_{suffix.upper()}",
            } for suffix in ("a", "b")
        }
        keys = dict(zip(("BH10_KEY_A", "BH10_KEY_B"), PROJECTS))
        with patch.dict(os.environ, {**keys, **{f"BH10_DSN_{key.upper()}": dsn for key, dsn in dsns.items()}}):
            tenants = load_tenants(config, GATEWAY, enabled=True)
        for tenant_id, tenant in tenants.items():
            suffix = tenant_id[-1]
            key = keys[f"BH10_KEY_{suffix.upper()}"]
            tenants[tenant_id] = replace(tenant, client=GatewayClient(GATEWAY, key, opener=self.gateway))
        self.access = FileAccess(self.access_path, tenants)
        query = Investigation.from_form(QUERY)
        original = Report(self.adapter.analyze(query.selection, query.change, access=self.access.read(self.reader)))
        self.path = next(iter(original.paths.values()))
        self.ref = next(ref for ref in self.path.evidence if ref.line == 15)
        self.excerpt = (ROOT / self.ref.file).read_text(encoding="utf-8").splitlines()[14].strip()
        self.grants = [{**asdict(self.ref), "excerpt": self.excerpt}]
        write_json(self.directory / "synthetic-grants.json", self.grants)
        self.restart()

    def restart(self, *, enabled=True):
        self.store = JobStore(self.database)
        self.background = Background(self.store, self.access, self.results, enabled=enabled)
        self.application = ReportApplication(self.adapter, access=self.access, background=self.background)

    def advance(self):
        self.clock += 12
        self.background.tick(self.clock)

    def request(self, path, *, form=None, token="a", extra=""):
        method = "GET" if form is None else "POST"
        body = b"" if form is None else urlencode(form).encode()
        headers = f"Host: {URL_HOST}\r\nOrigin: http://{URL_HOST}\r\n"
        if token is not None:
            headers += f"Authorization: Bearer {TOKENS[token]}\r\n"
        if form is not None:
            headers += f"Content-Type: application/x-www-form-urlencoded\r\nContent-Length: {len(body)}\r\n"
        raw = f"{method} {path} HTTP/1.0\r\n{headers}{extra}\r\n".encode() + body
        socket = MemorySocket(raw)
        ReportHandler(socket, ("127.0.0.1", 1), SimpleNamespace(
            application=self.application, hosts={URL_HOST}, site_origin=None,
        ))
        response = HTTPResponse(MemorySocket(socket.writer.getvalue()))
        response.begin()
        return response.status, response.getheader("Location"), response.read().decode("utf-8")

    def report(self, fields=QUERY):
        status, _, html = self.request("/report", form=fields)
        self.assertEqual(status, 200)
        report_id = re.search(r'name="report_id" value="([0-9a-f]+)"', html)[1]
        path_id = re.search(r'<article class="path" id="(path-[0-9a-f]+)"', html)[1]
        return report_id, path_id, html

    def enqueue(self, report_id, path_id, **extra):
        status, location, _ = self.request("/explain", form={
            **extra, "report_id": report_id, "path_id": path_id,
        })
        self.assertEqual((status, location), (303, f"/reports/{report_id}#{path_id}"))

    def successful(self, job, **metadata):
        result_ref = f"result:{job.task_id}"
        self.gateway.tasks[job.task_id].update(status="succeeded", result_ref=result_ref)
        target = self.results.path(self.reader.tenant_id, result_ref)
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        citation = metadata.pop("citation", self.ref.id)
        document = {
            **result_metadata(job.task_id, job.input), **metadata,
            "output": {
                "explanation": {"text": EXPLANATION, "evidence_ids": [citation]},
                "verification": [{"text": "重播移除欄位前後的合成回應。", "evidence_ids": [citation]}],
            },
        }
        write_json(target, document)

    def record(self, name, expected, actual):
        if self.output is not None:
            write_json(self.output / f"{name}.json", {"expected": expected, "actual": actual})
        self.assertEqual(actual, expected)

    def cite(self, html):
        return re.findall(r'class="citation" href="#([^"]+)"', html)

    def test_f_lost_receipt_survives_restart_and_reuses_original_body(self):
        for tenant in ("tenant-a", "tenant-b"):
            client = self.access.tenants[tenant].client
            self.assertEqual(list(client.agents("reviewer", workspace(tenant))), [AGENT])
        report_id, path_id, initial = self.report({**QUERY, "detail": "僅固定分析保留的合成備註"})
        self.assertIn("SummaryService.java", initial)
        self.enqueue(report_id, path_id, field="title", user_id="spoofed", evidence_id="e-forged")
        self.enqueue(report_id, path_id)
        self.assertFalse(self.gateway.posts)
        self.assertIn("等待背景送件", self.request(f"/reports/{report_id}")[2])

        self.gateway.lose_next_receipt = True
        self.advance()
        lost, = self.store.jobs(report_id)
        self.assertEqual((lost.status, lost.task_id, lost.reason), ("retrying", None, "transport_error"))
        self.restart()
        self.advance()
        self.advance()
        job, = self.store.jobs(report_id)
        self.assertEqual((job.status, job.task_id), ("queued", "task-1"))
        self.assertEqual(lost.payload, job.payload)
        self.assertEqual(job.input["change"]["field"], ["location"])
        self.assertEqual(job.input["evidence"], [{"id": self.ref.id, "excerpt": self.excerpt}])
        self.assertNotIn("合成備註", json.dumps(job.input, ensure_ascii=False))

        self.successful(job)
        self.advance()
        self.restart()
        self.enqueue(report_id, path_id)
        repeated_id, _, html = self.report({**QUERY, "detail": "僅固定分析保留的合成備註"})
        self.assertEqual(repeated_id, report_id)
        self.assertIn(EXPLANATION, html)
        self.assertNotIn("synthetic-project-a-key", html)
        self.assertTrue(all(call[2:] == ("test-project-a", "reviewer")
                            for call in self.gateway.calls if "/tasks" in call[1]))
        anchor = f"{path_id}-source-{self.path.evidence.index(self.ref) + 1}"
        expected = {
            "task_count": 1, "post_count": 2, "same_body": True, "task_id": "task-1",
            "citation_ids": [self.ref.id] * 2, "anchors": [anchor] * 2,
            "source": "SummaryService.java:15",
        }
        saved = self.store.report(report_id, self.reader)
        access = self.access.read(self.reader)
        explanation = self.background.explanations(self.reader, saved, Report(saved.analysis), access)[path_id]
        self.record("F", expected, {
            "task_count": len(self.gateway.tasks), "post_count": len(self.gateway.posts),
            "same_body": len(set(self.gateway.posts)) == 1,
            "task_id": self.store.jobs(report_id)[0].task_id,
            "citation_ids": [ref for claim in (explanation.explanation, *explanation.verification)
                             for ref in claim.evidence_ids],
            "anchors": self.cite(html), "source": Path(self.ref.file).name + f":{self.ref.line}",
        })

    def test_g_private_paths_revocation_and_late_result_keep_original_version(self):
        report_id, path_id, _ = self.report()
        self.enqueue(report_id, path_id)
        self.advance()
        old, = self.store.jobs(report_id)
        new_id, new_path, _ = self.report({**QUERY, "snapshots": f"{CATALOG}, {NEW_SUMMARY}"})
        self.assertNotEqual((report_id, path_id), (new_id, new_path))

        b_private, _, blocked = self.request("/report", form=QUERY, token="b")
        self.assertNotIn("SummaryService.java", blocked)
        b_shared, _, html = self.request("/report", form={**QUERY, "snapshots": f"{CATALOG}, {SEARCH}"}, token="b")
        self.assertEqual(b_shared, 200)
        self.assertIn("SearchService.java", html)
        b_get, _, _ = self.request(f"/reports/{report_id}", token="b", extra="X-Gateway-User-ID: reviewer\r\n")
        b_post, _, _ = self.request("/explain", form={"report_id": report_id, "path_id": path_id}, token="b")
        other_get, _, _ = self.request(f"/reports/{report_id}", token="other")
        spoof, _, _ = self.request("/report", form=QUERY, token=None, extra="X-Gateway-User-ID: reviewer\r\n")
        for username, tenant in (("reviewer", "tenant-b"), ("second-reviewer", "tenant-a")):
            current = self.access.tenants[tenant]
            with self.assertRaises(GatewayError) as error:
                current.client.task(username, old.task_id, project_id=current.binding.project_id,
                                    workspace_id=workspace(tenant), agent_id=AGENT)
            self.assertEqual(error.exception.status, 404)

        self.successful(old)
        self.advance()
        original = self.request(f"/reports/{report_id}")[2]
        self.assertIn(EXPLANATION, original)
        late = self.request(f"/reports/{new_id}")[2]
        self.assertIn("SummaryServiceV2.java", late)
        self.assertNotIn(EXPLANATION, late)

        pending_id, pending_path, _ = self.report({**QUERY, "detail": "撤權前入列"})
        self.enqueue(pending_id, pending_path)
        write_json(self.directory / "synthetic-grants.json", [])
        prior_posts = len(self.gateway.posts)
        self.advance()
        self.assertEqual(len(self.gateway.posts), prior_posts)
        old_status, _, after_excerpt = self.request(f"/reports/{report_id}")
        self.assertIn("SummaryService.java", after_excerpt)
        self.assertIn("目前無權查看此判讀", after_excerpt)
        self.assertNotIn(EXPLANATION, after_excerpt)
        self.admin.execute("DELETE FROM dataset_reader WHERE dataset_id='demo-a' AND consumer_id='tenant-a'")
        self.assertEqual(self.request("/report", form=QUERY)[0], 400)
        revoked, _, body = self.request(f"/reports/{report_id}")
        self.assertNotIn("SummaryService.java", body)
        self.record("G", {
            "foreign_report": 404, "foreign_dispatch": 404, "foreign_private_scope": 400,
            "same_tenant_wrong_user": 404, "spoofed_user_header": 401,
            "old_version_with_excerpt_revoked": 200, "old_version_with_snapshot_revoked": 404,
            "old_version_citations": [f"{path_id}-source-{self.path.evidence.index(self.ref) + 1}"] * 2,
            "new_version_citations": [], "revoked_citations": [], "revoked_job_status": "restricted",
        }, {
            "foreign_report": b_get, "foreign_dispatch": b_post, "foreign_private_scope": b_private,
            "same_tenant_wrong_user": other_get, "spoofed_user_header": spoof,
            "old_version_with_excerpt_revoked": old_status, "old_version_with_snapshot_revoked": revoked,
            "old_version_citations": self.cite(original),
            "new_version_citations": self.cite(late), "revoked_citations": self.cite(after_excerpt),
            "revoked_job_status": self.store.jobs(pending_id)[0].status,
        })

    def test_h_rejection_terminal_states_and_unapproved_ci_keep_fixed_reports(self):
        rejected_id, path_id, _ = self.report()
        self.enqueue(rejected_id, path_id)
        self.gateway.reject = True
        self.advance()
        self.gateway.reject = False
        terminal = {"rejected": rejected_id}
        for state, reason in (("failed", "execution_failed"), ("cancelled", "cancelled")):
            report_id, path_id, _ = self.report({**QUERY, "detail": state})
            terminal[state] = report_id
            self.enqueue(report_id, path_id)
            self.advance()
            job, = self.store.jobs(report_id)
            self.gateway.tasks[job.task_id].update(status=state, reason_code=reason)
            self.advance()
        self.restart()
        prior_posts = len(self.gateway.posts)
        self.advance()
        evidence = []
        for state, label in (
            ("rejected", "Gateway 拒絕送件"), ("failed", "背景任務執行失敗"), ("cancelled", "背景任務已取消"),
        ):
            status, _, html = self.request(f"/reports/{terminal[state]}")
            self.assertEqual(status, 200)
            self.assertIn(label, html)
            self.assertIn("SummaryService.java", html)
            self.assertNotIn("Private response detail", html)
            evidence.extend(self.cite(html))
        ci_status, _, ci = self.request("/report", form=QUERY, token="ci")
        self.assertIn("AI 判讀已停用", ci)
        self.assertIn("SummaryService.java", ci)
        self.assertNotIn("產生 AI 判讀", ci)
        ci_dispatch, _, _ = self.request("/explain", form={"report_id": rejected_id, "path_id": path_id}, token="ci")
        self.restart(enabled=False)
        disabled_status, _, disabled = self.request(f"/reports/{rejected_id}")
        self.assertIn("AI 判讀已停用", disabled)
        self.assertIn("SummaryService.java", disabled)
        self.record("H", {
            "states": {"rejected": "policy_denied", "failed": "execution_failed", "cancelled": "cancelled"},
            "ci_report": 200, "ci_launch": 404, "disabled_report": 200, "additional_posts": 0, "citations": [],
        }, {
            "states": {self.store.jobs(report_id)[0].status: self.store.jobs(report_id)[0].reason
                       for report_id in terminal.values()},
            "ci_report": ci_status, "ci_launch": ci_dispatch, "disabled_report": disabled_status,
            "additional_posts": len(self.gateway.posts) - prior_posts, "citations": evidence + self.cite(ci),
        })

    def test_current_grant_and_dataset_are_required(self):
        query = Investigation.from_form(QUERY)
        access = self.access.read(self.reader)
        switch = replace(access, dsn=self.access.tenants["tenant-b"].dsn)
        from bloodhound.knowledge import KnowledgeUnavailable
        with self.assertRaises(KnowledgeUnavailable) as foreign:
            self.adapter.analyze(query.selection, query.change, access=switch)
        missing = Investigation.from_form({**QUERY, "snapshots": f"{CATALOG}, missing"})
        with self.assertRaises(KnowledgeUnavailable) as absent:
            self.adapter.analyze(missing.selection, missing.change, access=access)
        self.assertEqual(str(foreign.exception), str(absent.exception))
        self.policy["readers"][0]["grant"]["expires_at"] = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
        write_json(self.access_path, self.policy)
        self.assertEqual(self.request("/report", form=QUERY)[0], 401)

    def test_task_scope_and_result_envelope_and_citations_must_match(self):
        report_id, path_id, _ = self.report()
        self.enqueue(report_id, path_id)
        self.advance()
        job, = self.store.jobs(report_id)
        self.successful(job)
        task = self.gateway.tasks[job.task_id]
        task["workspace_id"] = "wrong-workspace"
        self.advance()
        self.assertEqual(self.store.jobs(report_id)[0].reason, "task_scope_mismatch")
        self.assertNotIn(EXPLANATION, self.request(f"/reports/{report_id}")[2])
        task["workspace_id"] = workspace("a")
        del task["agent_id"]  # Historical Corgi v1 status can omit this field.
        self.advance()
        self.assertIn(EXPLANATION, self.request(f"/reports/{report_id}")[2])
        for forged in (
            {"task_id": "task-stale"}, {"report_id": "wrong-report"}, {"input_digest": "sha256:stale"},
            {"citation": next(ref.id for ref in self.path.evidence if ref != self.ref)},
        ):
            with self.subTest(forged=forged):
                self.successful(job, **forged)
                _, _, html = self.request(f"/reports/{report_id}")
                self.assertIn("缺少有效的證據引用", html)
                self.assertNotIn(EXPLANATION, html)
                self.assertEqual(self.cite(html), [])
