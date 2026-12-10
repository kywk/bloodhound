"""Host-verified readers and live permissions for versioned snapshots."""

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re

from dogstack.access import ReaderIdentity
from psycopg import Error as StoreError

from bloodhound.knowledge import can_read, connect, reader_from_grant

from .evidence import ExcerptGrants
from .gateway import GatewayClient, is_id


@dataclass(frozen=True)
class Reader:
    tenant_id: str
    user_id: str


@dataclass(frozen=True)
class ReaderAccess:
    identity: ReaderIdentity
    dsn: str
    grants: ExcerptGrants
    may_dispatch: bool

    def can_read(self, analysis: dict) -> bool:
        try:
            with connect(self.dsn) as connection:
                return can_read(connection, self.identity, analysis["snapshots"])
        except (StoreError, KeyError, TypeError, ValueError):
            return False


@dataclass(frozen=True)
class AgentBinding:
    gateway_url: str
    project_id: str
    workspace_id: str
    agent_id: str
    agent_revision: int
    assignment_revision: int
    skill_id: str
    skill_version: str

    def destination(self) -> tuple[str, str, str]:
        return self.gateway_url, self.project_id, self.workspace_id


@dataclass(frozen=True)
class Tenant:
    binding: AgentBinding
    ci_user_id: str | None = None
    client: GatewayClient | None = None
    consumer: str | None = None
    dsn: str | None = None


def load_tenants(records: dict, url: str, *, enabled: bool) -> dict[str, Tenant]:
    tenants = {}
    projects = set()
    key_names = set()
    keys = set()
    for tenant_id, row in records.items():
        binding = AgentBinding(
            url, row["project_id"], row["workspace_id"], row["agent_id"], row["agent_revision"],
            row["assignment_revision"], row["skill_id"], row["skill_version"],
        )
        ci_user = row.get("ci_user_id")
        key_env = row["project_key_env"]
        consumer = row["dogstack_consumer"]
        dsn_env = row["dogstack_dsn_env"]
        if (not all(map(is_id, (tenant_id, consumer, binding.project_id, binding.workspace_id, binding.agent_id,
                                binding.skill_id, binding.skill_version)))
                or not all(type(value) is int and value > 0
                           for value in (binding.agent_revision, binding.assignment_revision))
                or binding.project_id in projects or (ci_user is not None and not is_id(ci_user))
                or not isinstance(key_env, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", key_env)
                or key_env in key_names or not isinstance(dsn_env, str)
                or not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", dsn_env)):
            raise ValueError("租戶須配置獨立 Project、Workspace、Agent/skill 版本及身分設定。")
        key = os.environ.get(key_env) if enabled else None
        if key in keys:
            raise ValueError("不同 Project 須使用各自的消費端憑證。")
        tenants[tenant_id] = Tenant(binding, ci_user, GatewayClient(url, key) if key else None, consumer, os.environ.get(dsn_env))
        projects.add(binding.project_id)
        key_names.add(key_env)
        if key:
            keys.add(key)
    if not tenants:
        raise ValueError("請至少設定一個租戶。")
    return tenants


class FileAccess:
    """Read the trusted host's verified Corgi grants and excerpt policies."""

    def __init__(self, path: Path, tenants: dict[str, Tenant]):
        self.path = path
        self.tenants = tenants

    def authenticate(self, authorization: str) -> Reader | None:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not re.fullmatch(r"[!-~]{1,512}", token):
            return None
        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        _, tokens = self._policy()
        return tokens.get(token_hash)

    def read(self, reader: Reader) -> ReaderAccess | None:
        readers, _ = self._policy()
        record = readers.get(reader)
        if record is None:
            return None
        identity, kind, grant_path = record
        tenant = self.tenants[reader.tenant_id]
        may_dispatch = kind == "manual" or reader.user_id == tenant.ci_user_id
        grants = ExcerptGrants()
        if grant_path is not None:
            try:
                grants = ExcerptGrants.load(self.path.parent / grant_path)
            except (OSError, ValueError, KeyError, TypeError, RecursionError):
                pass
        return ReaderAccess(identity, tenant.dsn, grants, may_dispatch)

    def _policy(self) -> tuple[dict, dict]:
        try:
            policy = json.loads(self.path.read_text(encoding="utf-8"))
            readers = {}
            tokens = {}
            for row in policy["readers"]:
                tenant_id = row["tenant_id"]
                tenant = self.tenants[tenant_id]
                try:
                    identity = reader_from_grant(
                        row["grant"], tenant.consumer, project=tenant.binding.project_id,
                        workspace=tenant.binding.workspace_id,
                    )
                except PermissionError:
                    continue
                if not tenant.dsn:
                    continue
                reader = Reader(tenant_id, identity.user_id)
                token_hash, kind, grants = row["token_sha256"], row["kind"], row.get("grants")
                if (reader in readers or not is_id(reader.user_id)
                        or not re.fullmatch(r"[0-9a-f]{64}", token_hash) or token_hash in tokens
                        or kind not in ("manual", "ci")
                        or (grants is not None and (not isinstance(grants, str) or not grants))):
                    raise ValueError("讀者登記含無效或重複身分。")
                readers[reader] = (identity, kind, grants)
                tokens[token_hash] = reader
            return readers, tokens
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            return {}, {}
