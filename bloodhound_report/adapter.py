"""Resolve selected versions and run reports through Dogstack."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from dogstack.deployment import resolve_deployment

from bloodhound.analysis import analyze
from bloodhound.knowledge import Deployment, KnowledgeUnavailable, Scope, Version, connect


class InvestigationError(ValueError):
    pass


def parse_instant(value: str) -> datetime:
    try:
        instant = datetime.fromisoformat(value)
    except (TypeError, ValueError, OverflowError) as error:
        raise InvestigationError("請以 ISO 8601 填寫時間，並包含時區。") from error
    if instant.utcoffset() is None:
        raise InvestigationError("請以 ISO 8601 填寫時間，並包含時區。")
    return instant


@dataclass(frozen=True)
class Selection:
    snapshots: tuple[str, ...] = ()
    environment: str | None = None
    at: datetime | None = None


class AnalysisAdapter(Protocol):
    def analyze(self, selection: Selection, change: dict, **options) -> dict:
        """Return the deterministic Bloodhound analysis report."""


class DogstackAdapter:
    def __init__(self, *, services=(), versions=None, dsn=None, identity=None):
        self.services = tuple(services)
        self.versions = dict(versions or {})
        self.handles = {(value.service, value.commit): key for key, value in self.versions.items()}
        self.dsn = dsn
        self.identity = identity

    def analyze(self, selection, change, *, access=None, **options):
        dsn, identity = (access.dsn, access.identity) if access is not None else (self.dsn, self.identity)
        if dsn is None or identity is None:
            raise KnowledgeUnavailable
        provider = change["providerSnapshot"]
        with connect(dsn) as connection:
            if selection.at is None:
                scope = Scope({handle: self._version(handle) for handle in selection.snapshots})
            else:
                deployment = Deployment(selection.environment, selection.at)
                scope = self._deployment_scope(connection, identity, deployment, provider)
                if provider not in scope.versions:
                    selected = [key for key, value in scope.versions.items() if value.service == provider]
                    if len(selected) == 1:
                        provider = selected[0]
            if provider not in scope.versions:
                raise KnowledgeUnavailable
            return analyze(connection, identity, scope, {**change, "providerSnapshot": provider}, **options)

    def _version(self, handle):
        return self.versions[handle] if handle in self.versions else Version.parse(handle)

    def _deployment_scope(self, connection, identity, deployment, provider):
        versions = {}
        services = dict.fromkeys((*self.services, self._version(provider).service))
        for service in services:
            resolved = resolve_deployment(
                connection, identity, service=service, environment=deployment.environment, at=deployment.at,
            )
            for candidate in resolved.candidates:
                version = Version(service, candidate.commit)
                handle = self.handles.get((service, candidate.commit), version.handle)
                versions[handle] = version
        return Scope(versions, deployment)
