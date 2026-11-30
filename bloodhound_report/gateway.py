"""Corgi HTTP v1 consumer calls, made with the original user on the backend."""

from dataclasses import dataclass
from http.client import HTTPException
import json
import re
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


_MAX_JSON = 1024 * 1024
_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127}")
_TASK_STATES = {
    "queued", "running", "waiting_input", "cancelling", "succeeded", "failed", "cancelled",
}
_REASONS = {
    "no_eligible_node", "capacity_exhausted", "project_concurrency_exhausted",
    "model_not_ready", "model_budget_exhausted", "cancelled", "policy_revoked",
    "lease_expired", "execution_failed", "input_required",
}
_ERRORS = {
    "unauthenticated", "forbidden", "not_found", "policy_denied",
    "invalid_request", "idempotency_conflict", "invalid_state",
}


def is_id(value: object) -> bool:
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def gateway_url(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("Gateway 位址須為文字。")
    parts = urlsplit(value)
    if (not parts.hostname or parts.username is not None or parts.password is not None
            or parts.query or parts.fragment or parts.port == 0
            or any(char.isspace() for char in value)
            or not (parts.scheme == "https" or (
                parts.scheme == "http" and parts.hostname in {"127.0.0.1", "::1"}
            ))):
        raise ValueError("Gateway 位址須使用 HTTPS，合成重播可使用本機迴路 HTTP。")
    return value.rstrip("/")


class GatewayError(Exception):
    def __init__(self, code: str, *, retryable: bool = False, status: int = 0):
        super().__init__(code)
        self.code = code
        self.retryable = retryable
        self.status = status


@dataclass(frozen=True)
class TaskStatus:
    status: str
    reason: str | None
    result_ref: str | None


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _read_json(response) -> dict:
    body = response.read(_MAX_JSON + 1)
    if len(body) > _MAX_JSON:
        raise ValueError("Gateway response is too large")
    value = json.loads(body.decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Gateway response must be an object")
    return value


class GatewayClient:
    def __init__(self, url: str, project_key: str, *, timeout: float = 3.0, opener=None):
        if re.fullmatch(r"[!-~]+", project_key) is None:
            raise ValueError("Gateway Project key 格式不符。")
        self.url = gateway_url(url)
        self._key = project_key
        self.timeout = timeout
        self._opener = opener if opener is not None else build_opener(ProxyHandler({}), _NoRedirect())

    def agents(self, user_id: str, workspace_id: str) -> dict[str, str]:
        query = urlencode({"workspace_id": workspace_id})
        agents = self._request(user_id, "/agents?" + query, 200).get("agents")
        if not isinstance(agents, list) or any(
            not isinstance(agent, dict) or not is_id(agent.get("id"))
            or not isinstance(agent.get("name"), str) for agent in agents
        ):
            raise GatewayError("invalid_response", retryable=True)
        return {agent["id"]: agent["name"] for agent in agents}

    def submit(self, user_id: str, body: str) -> str:
        task_id = self._request(user_id, "/tasks", 202, body=body).get("task_id")
        if not is_id(task_id):
            # Acceptance may have happened even when its receipt is unusable.
            raise GatewayError("invalid_response", retryable=True)
        return task_id

    def task(
        self, user_id: str, task_id: str, *, project_id: str, workspace_id: str, agent_id: str,
    ) -> TaskStatus:
        if not is_id(task_id):
            raise GatewayError("invalid_response", retryable=True)
        task = self._request(user_id, "/tasks/" + task_id, 200)
        if (task.get("task_id") != task_id or task.get("project_id") != project_id
                or task.get("workspace_id") != workspace_id or task.get("user_id") != user_id
                or task.get("agent_id", agent_id) != agent_id):
            raise GatewayError("task_scope_mismatch", status=404)
        state = task.get("status")
        if not isinstance(state, str) or state not in _TASK_STATES:
            raise GatewayError("invalid_response", retryable=True)
        reason = task.get("reason_code")
        ref = task.get("result_ref")
        return TaskStatus(
            state, reason if isinstance(reason, str) and reason in _REASONS else None,
            ref if state == "succeeded" and is_id(ref) else None,
        )

    def _request(self, user_id: str, path: str, expected: int, *, body: str | None = None) -> dict:
        if not is_id(user_id):
            raise GatewayError("unauthenticated", status=401)
        headers = {
            "Authorization": f"Bearer {self._key}", "X-Gateway-User-ID": user_id,
            "Accept": "application/json",
        }
        data = None
        if body is not None:
            data = body.encode("ascii")
            if len(data) > _MAX_JSON:
                raise GatewayError("invalid_request", status=400)
            headers["Content-Type"] = "application/json"
        request = Request(self.url + "/v1" + path, data=data, headers=headers)
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                if response.status != expected:
                    raise GatewayError("invalid_response", retryable=True)
                return _read_json(response)
        except HTTPError as error:
            code = None
            with error:
                try:
                    detail = _read_json(error).get("error")
                    if isinstance(detail, dict):
                        code = detail.get("code")
                except (OSError, HTTPException, ValueError, RecursionError):
                    pass
            retryable = error.code in {408, 429} or 500 <= error.code <= 599
            safe_code = code if isinstance(code, str) and code in _ERRORS else "gateway_error"
            raise GatewayError(safe_code, retryable=retryable, status=error.code) from None
        except (OSError, HTTPException):
            raise GatewayError("transport_error", retryable=True) from None
        except (ValueError, RecursionError):
            raise GatewayError("invalid_response", retryable=True) from None
