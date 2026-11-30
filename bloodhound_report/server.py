"""Serve a report within one deployment-authorized reader scope."""

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl

from .adapter import AnalysisAdapter, InvestigationError
from .evidence import ExcerptGrants
from .explanation import Model, explain
from .investigation import Investigation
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
        defaults: dict[str, str] | None = None,
        demo: bool = False,
    ):
        self.adapter = adapter
        self.grants = grants if grants is not None else ExcerptGrants()
        self.model = model
        self.defaults = defaults or {"protocol": "http"}
        self.demo = demo

    def render(self, fields: dict[str, str], **context) -> str:
        return page(fields, demo=self.demo, model_enabled=self.model is not None, **context)

    def submit(self, fields: dict[str, str], *, path_id: str | None = None) -> tuple[int, str]:
        try:
            investigation = Investigation.from_form(fields)
            report = Report(self.adapter.analyze(investigation.selection, investigation.change))
        except InvestigationError as error:
            return HTTPStatus.BAD_REQUEST, self.render(fields, error=str(error))
        except (KeyError, TypeError, ValueError):
            return HTTPStatus.BAD_GATEWAY, self.render(
                fields, error="無法讀取查詢引擎的報告。請確認快照及引擎版本。",
            )
        if path_id is None:
            return HTTPStatus.OK, self.render(fields, report=report)
        path = report.paths.get(path_id)
        if path is None or report.resolution["status"] != "resolved":
            return HTTPStatus.CONFLICT, self.render(
                fields, report=report, error="原路徑已失效。請從這份報告重新選擇路徑。",
            )
        explanation = explain(path, investigation.change, self.grants, self.model)
        return HTTPStatus.OK, self.render(fields, report=report, path_id=path_id, ai=explanation)


class ReportServer(ThreadingHTTPServer):
    def __init__(self, port: int, application: ReportApplication):
        self.application = application
        super().__init__(("127.0.0.1", port), ReportHandler)
        self.hosts = {f"127.0.0.1:{self.server_port}", f"localhost:{self.server_port}"}
        if self.server_port == 80:
            self.hosts.update(("127.0.0.1", "localhost"))


class ReportHandler(BaseHTTPRequestHandler):
    server_version = "Bloodhound"
    sys_version = ""
    timeout = 15

    def do_GET(self):
        if not self._same_origin():
            return
        if self.path == "/":
            self._html(HTTPStatus.OK, self.server.application.render(self.server.application.defaults))
        elif self.path in _ASSETS:
            filename, content_type = _ASSETS[self.path]
            self._respond(HTTPStatus.OK, Path(__file__).with_name(filename).read_bytes(), content_type)
        else:
            self._plain_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if not self._same_origin():
            return
        if self.path not in ("/report", "/explain"):
            self._plain_error(HTTPStatus.NOT_FOUND)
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
        status, result = self.server.application.submit(fields, path_id=path_id)
        self._html(status, result)

    def _same_origin(self) -> bool:
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        if host not in self.server.hosts or (origin is not None and origin != f"http://{host}") or (
            self.headers.get("Sec-Fetch-Site") == "cross-site"
        ):
            self._plain_error(HTTPStatus.FORBIDDEN)
            return False
        return True

    def _plain_error(self, status: HTTPStatus):
        self._respond(status, status.phrase.encode("ascii"), "text/plain; charset=utf-8")

    def _html(self, status: int, html: str):
        self._respond(status, html.encode("utf-8", "xmlcharrefreplace"), "text/html; charset=utf-8")

    def _respond(self, status: int, body: bytes, content_type: str):
        self.send_response(status)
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
