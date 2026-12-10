"""Serve a report within one deployment-authorized reader scope."""

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import sqlite3
from urllib.parse import parse_qsl, urlsplit

from psycopg import Error as StoreError

from bloodhound.knowledge import KnowledgeUnavailable

from .access import FileAccess, Reader
from .adapter import AnalysisAdapter, InvestigationError
from .background import Background
from .evidence import ExcerptGrants
from .explanation import Model, explain
from .investigation import FORM_FIELDS, Investigation
from .report import Report
from .view import page


_ASSETS = {
    "/assets/report.css": ("report.css", "text/css; charset=utf-8"),
    "/assets/report.js": ("report.js", "text/javascript; charset=utf-8"),
}
_CONTENT_SECURITY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; "
    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)


class ReportApplication:
    def __init__(
        self,
        adapter: AnalysisAdapter,
        *,
        grants: ExcerptGrants | None = None,
        model: Model | None = None,
        access: FileAccess | None = None,
        background: Background | None = None,
        defaults: dict[str, str] | None = None,
        demo: bool = False,
    ):
        if access is not None and (grants is not None or model is not None):
            raise ValueError("站點模式須使用逐讀者快照與節錄授權。")
        if background is not None and background.access is not access:
            raise ValueError("背景送件須使用與報告相同的讀者授權。")
        self.adapter = adapter
        self.grants = grants if grants is not None else ExcerptGrants()
        self.model = model
        self.access = access
        self.background = background
        self.defaults = defaults or {"protocol": "http"}
        self.demo = demo

    def render(self, fields: dict[str, str], **context) -> str:
        context.setdefault("model_enabled", self.model is not None)
        return page(fields, demo=self.demo, **context)

    def submit(
        self, fields: dict[str, str], *, path_id: str | None = None, reader: Reader | None = None,
    ) -> tuple[int, str]:
        adapter = self.adapter
        access = None
        if self.access is not None:
            access = self.access.read(reader) if reader is not None else None
            if access is None:
                return HTTPStatus.UNAUTHORIZED, self.render(self.defaults, error="請重新登入。")
        try:
            investigation = Investigation.from_form(fields)
            options = {"access": access} if access is not None else {}
            report = Report(adapter.analyze(investigation.selection, investigation.change, **options))
        except (InvestigationError, KnowledgeUnavailable) as error:
            return HTTPStatus.BAD_REQUEST, self.render(fields, error=str(error))
        except (KeyError, TypeError, ValueError, StoreError):
            return HTTPStatus.BAD_GATEWAY, self.render(
                fields, error="無法讀取查詢引擎的報告。請確認快照及引擎版本。",
            )
        if path_id is None:
            if (self.background and self.background.enabled and access and access.may_dispatch
                    and report.resolution["status"] == "resolved"):
                try:
                    saved_id = self.background.store.save(
                        reader, {key: fields[key] for key in FORM_FIELDS if key in fields}, report.analysis,
                    )
                except sqlite3.Error:
                    return HTTPStatus.OK, self.render(fields, report=report, model_status="unavailable")
                status, saved_page = self.saved_report(saved_id, reader)
                if status != HTTPStatus.SERVICE_UNAVAILABLE:
                    return status, saved_page
                return HTTPStatus.OK, self.render(fields, report=report, model_status="unavailable")
            return HTTPStatus.OK, self.render(fields, report=report)
        path = report.paths.get(path_id)
        if path is None or report.resolution["status"] != "resolved":
            return HTTPStatus.CONFLICT, self.render(
                fields, report=report, error="原路徑已失效。請從這份報告重新選擇路徑。",
            )
        explanation = explain(path, investigation.change, self.grants, self.model)
        return HTTPStatus.OK, self.render(fields, report=report, explanations={path_id: explanation})

    def saved_report(
        self, report_id: str, reader: Reader, *, start_path: str | None = None,
    ) -> tuple[int, str]:
        background = self.background
        if background is None or re.fullmatch(r"[0-9a-f]{32}", report_id) is None:
            return HTTPStatus.NOT_FOUND, ""
        try:
            saved = background.store.report(report_id, reader)
            access = self.access.read(reader)
            if saved is None or access is None or not access.can_read(saved.analysis):
                return HTTPStatus.NOT_FOUND, ""
            report = Report(saved.analysis)
            model_enabled = background.enabled and access.may_dispatch
            explanations = background.explanations(reader, saved, report, access) if model_enabled else {}
        except sqlite3.Error:
            return HTTPStatus.SERVICE_UNAVAILABLE, ""
        context = {
            "report": report, "saved_id": saved.id, "model_enabled": model_enabled, "explanations": explanations,
        }
        if start_path is not None and model_enabled:
            path = report.paths.get(start_path)
            if path is None or report.resolution["status"] != "resolved":
                return HTTPStatus.CONFLICT, self.render(
                    saved.fields, **context, error="原路徑已失效。請從這份報告重新選擇路徑。",
                )
            if start_path in explanations:
                return HTTPStatus.SEE_OTHER, f"/reports/{saved.id}#{path.id}"
            try:
                explanation = background.enqueue(reader, saved, path, access)
            except sqlite3.Error:
                return HTTPStatus.OK, self.render(saved.fields, **context, model_status="unavailable")
            if explanation is None:
                return HTTPStatus.SEE_OTHER, f"/reports/{saved.id}#{path.id}"
            explanations[start_path] = explanation
        return HTTPStatus.OK, self.render(saved.fields, **context)


class ReportServer(ThreadingHTTPServer):
    def __init__(self, port: int, application: ReportApplication, *, site_origin: str | None = None):
        self.application = application
        self.site_origin = site_origin
        if site_origin is not None:
            if not isinstance(site_origin, str):
                raise ValueError("網站來源須為文字。")
            parts = urlsplit(site_origin)
            if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                    or parts.port == 0 or parts.path or parts.query or parts.fragment
                    or any(c.isspace() for c in site_origin)):
                raise ValueError("網站來源須為 HTTPS 的 scheme://host[:port]。")
        super().__init__(("127.0.0.1", port), ReportHandler)
        self.hosts = {f"127.0.0.1:{self.server_port}", f"localhost:{self.server_port}"}
        if self.server_port == 80:
            self.hosts.update(("127.0.0.1", "localhost"))
        if self.site_origin is not None:
            self.hosts.add(parts.netloc)


class ReportHandler(BaseHTTPRequestHandler):
    server_version = "Bloodhound"
    sys_version = ""
    timeout = 15

    def do_GET(self):
        if not self._same_origin():
            return
        if self.path in _ASSETS:
            filename, content_type = _ASSETS[self.path]
            self._respond(HTTPStatus.OK, Path(__file__).with_name(filename).read_bytes(), content_type)
            return
        application = self.server.application
        reader = self._reader()
        if application.access is not None and reader is None:
            self._plain_error(HTTPStatus.UNAUTHORIZED)
            return
        if self.path == "/":
            self._html(HTTPStatus.OK, application.render(application.defaults))
            return
        if self.path.startswith("/reports/") and reader is not None:
            self._saved_response(*application.saved_report(self.path.removeprefix("/reports/"), reader))
            return
        self._plain_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if not self._same_origin():
            return
        if self.path not in ("/report", "/explain"):
            self._plain_error(HTTPStatus.NOT_FOUND)
            return
        application = self.server.application
        reader = self._reader()
        if application.access is not None and reader is None:
            self._plain_error(HTTPStatus.UNAUTHORIZED)
            return
        if self.headers.get_content_type() != "application/x-www-form-urlencoded":
            self._plain_error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
            if length < 1:
                raise ValueError("Empty form")
            if length > 65536:
                self._plain_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                return
            body = self.rfile.read(length)
            pairs = parse_qsl(
                body.decode("utf-8"), keep_blank_values=True, strict_parsing=True,
                errors="strict", max_num_fields=24,
            )
            fields = dict(pairs)
            if len(body) != length or len(fields) != len(pairs):
                raise ValueError("Invalid form")
        except (ValueError, TimeoutError):
            self._plain_error(HTTPStatus.BAD_REQUEST)
            return
        path_id = fields.get("path_id", "") if self.path == "/explain" else None
        if path_id is not None and application.background is not None and reader is not None:
            self._saved_response(*application.saved_report(fields.get("report_id", ""), reader, start_path=path_id))
            return
        status, result = application.submit(fields, path_id=path_id, reader=reader)
        self._html(status, result)

    def _reader(self) -> Reader | None:
        access = self.server.application.access
        authorizations = self.headers.get_all("Authorization", [])
        return access.authenticate(authorizations[0]) if access is not None and len(authorizations) == 1 else None

    def _saved_response(self, status, body):
        if status == HTTPStatus.SEE_OTHER:
            self._respond(status, b"", "text/plain; charset=utf-8", location=body)
        elif body:
            self._html(status, body)
        else:
            self._plain_error(status)

    def _same_origin(self) -> bool:
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        expected_origin = self.server.site_origin or f"http://{host}"
        if host not in self.server.hosts or (origin is not None and origin != expected_origin) or (
            self.headers.get("Sec-Fetch-Site") == "cross-site"
        ):
            self._plain_error(HTTPStatus.FORBIDDEN)
            return False
        return True

    def _plain_error(self, status: HTTPStatus):
        self._respond(status, status.phrase.encode("ascii"), "text/plain; charset=utf-8")

    def _html(self, status: int, html: str):
        self._respond(status, html.encode("utf-8", "xmlcharrefreplace"), "text/html; charset=utf-8")

    def _respond(self, status: int, body: bytes, content_type: str, *, location: str | None = None):
        self.send_response(status)
        if location is not None:
            self.send_header("Location", location)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", _CONTENT_SECURITY)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        # Investigations and model traffic can include reader-scoped data.
        pass
