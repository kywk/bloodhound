"""Host-verified readers and live permissions for versioned snapshots."""

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re

from .evidence import ExcerptGrants
from .gateway import GatewayClient, is_id


@dataclass(frozen=True)
class Reader:
    tenant_id: str
    user_id: str


@dataclass(frozen=True)
class SnapshotVersion:
    id: str
    commit: str | None
    content_digest: str | None

    @classmethod
    def of(cls, snapshot_id: str, snapshot: dict | None) -> "SnapshotVersion":
        if snapshot is None or snapshot.get("indexed") is False:
            return cls(snapshot_id, None, None)
        return cls(snapshot_id, snapshot["commit"], snapshot["content_digest"])

    @classmethod
    def from_json(cls, row: dict) -> "SnapshotVersion":
        version = cls(row["id"], row["commit"], row["content_digest"])
        if not isinstance(version.id, str) or not version.id or not (
            (version.commit is None and version.content_digest is None)
            or (isinstance(version.commit, str) and isinstance(version.content_digest, str)
                and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", version.commit)
                and re.fullmatch(r"sha256:[0-9a-f]{64}", version.content_digest))
        ):
            raise ValueError("快照權限須指定識別碼、提交及內容摘要。")
        return version


@dataclass(frozen=True)
class ReaderAccess:
    snapshots: frozenset[SnapshotVersion]
    grants: ExcerptGrants
    may_dispatch: bool

    def can_read(self, analysis: dict) -> bool:
        return all(SnapshotVersion.of(row["id"], row) in self.snapshots
                   for row in analysis["snapshots"])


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
        if (not all(map(is_id, (tenant_id, binding.project_id, binding.workspace_id, binding.agent_id,
                                binding.skill_id, binding.skill_version)))
                or not all(type(value) is int and value > 0
                           for value in (binding.agent_revision, binding.assignment_revision))
                or binding.project_id in projects or (ci_user is not None and not is_id(ci_user))
                or not isinstance(key_env, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", key_env)
                or key_env in key_names):
            raise ValueError("租戶須配置獨立 Project、Workspace、Agent/skill 版本及身分設定。")
        key = os.environ.get(key_env) if enabled else None
        if key in keys:
            raise ValueError("不同 Project 須使用各自的消費端憑證。")
        tenants[tenant_id] = Tenant(binding, ci_user, GatewayClient(url, key) if key else None)
        projects.add(binding.project_id)
        key_names.add(key_env)
        if key:
            keys.add(key)
    if not tenants:
        raise ValueError("請至少設定一個租戶。")
    return tenants


class FileAccess:
    """Read the site's atomically published ownership and reader policy on each use."""

    def __init__(self, path: Path, tenants: dict[str, Tenant]):
        self.path = path
        self.tenants = tenants

    def authenticate(self, authorization: str) -> Reader | None:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not re.fullmatch(r"[!-~]{1,512}", token):
            return None
        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        _, _, tokens = self._policy()
        return tokens.get(token_hash)

    def read(self, reader: Reader) -> ReaderAccess | None:
        visibility, readers, _ = self._policy()
        record = readers.get(reader)
        if record is None:
            return None
        versions, kind, grant_path = record
        tenant = self.tenants[reader.tenant_id]
        may_dispatch = kind == "manual" or reader.user_id == tenant.ci_user_id
        grants = ExcerptGrants()
        if grant_path is not None:
            try:
                grants = ExcerptGrants.load(self.path.parent / grant_path)
            except (OSError, ValueError, KeyError, TypeError, RecursionError):
                # The fixed report only needs snapshot permission.
                pass
        return ReaderAccess(
            frozenset(version for version in versions if reader.tenant_id in visibility.get(version, ())),
            grants, may_dispatch,
        )

    def _policy(self) -> tuple[dict, dict, dict]:
        try:
            policy = json.loads(self.path.read_text(encoding="utf-8"))
            visibility = {}
            readers = {}
            tokens = {}
            for row in policy["snapshots"]:
                version = SnapshotVersion.from_json(row)
                shared_with = row["shared_with"]
                if (version in visibility or not isinstance(shared_with, list)
                        or any(tenant not in self.tenants for tenant in (row["owner"], *shared_with))):
                    raise ValueError("快照共讀清單含未登記租戶或重複資料。")
                visibility[version] = frozenset((row["owner"], *shared_with))
            for row in policy["readers"]:
                reader = Reader(row["tenant_id"], row["user_id"])
                token_hash, kind = row["token_sha256"], row["kind"]
                grants, snapshots = row.get("grants"), row["snapshots"]
                if (reader in readers or reader.tenant_id not in self.tenants or not is_id(reader.user_id)
                        or not re.fullmatch(r"[0-9a-f]{64}", token_hash) or token_hash in tokens
                        or kind not in ("manual", "ci") or not isinstance(snapshots, list)
                        or (grants is not None and (not isinstance(grants, str) or not grants))):
                    raise ValueError("讀者登記含無效或重複身分。")
                readers[reader] = (tuple(map(SnapshotVersion.from_json, snapshots)), kind, grants)
                tokens[token_hash] = reader
            return visibility, readers, tokens
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            return {}, {}, {}
