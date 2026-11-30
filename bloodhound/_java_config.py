"""Validate deployment bindings for the Java extractor."""

import os
from pathlib import Path

from dogstack.snapshot import read_json


def java_config(config: dict, path: Path | None = None) -> dict:
    if path is None:
        configured_path = os.environ.get("BLOODHOUND_JAVA_CONFIG")
        if not configured_path:
            return config
        path = Path(configured_path)
    repositories = read_json(path)
    if not isinstance(repositories, dict):
        raise ValueError("Java 映射檔須以儲存庫識別碼為鍵")
    overrides = repositories.get(config["repo"])
    if overrides is None:
        return config

    java = dict(config.get("java", {}))
    for group, bindings in overrides.get("java", {}).items():
        if isinstance(bindings, dict):
            java[group] = {**java.get(group, {}), **bindings}
        else:
            java[group] = bindings
    clients = dict(config.get("http_clients", {}))
    for signature, binding in overrides.get("http_clients", {}).items():
        clients[signature] = {**clients.get(signature, {}), **binding}
    return {**config, "java": java, "http_clients": clients}


def _path(value) -> bool:
    return isinstance(value, list) and all(isinstance(part, str) and part for part in value)


def _accessor(binding: dict, *, transport: bool = False) -> bool:
    if not isinstance(binding, dict) or not _path(binding.get("path")):
        return False
    if "type" in binding and (not isinstance(binding["type"], str) or not binding["type"]):
        return False
    if "type_argument" in binding:
        return transport and type(binding["type_argument"]) is int and binding["type_argument"] >= 0
    return True


def validate_java_bindings(config: dict) -> None:
    settings = config.get("java", {})
    for key in ("classpath", "sourcepath", "type_tokens", "logging"):
        members = settings.get(key, [])
        if not isinstance(members, list) or any(not isinstance(value, str) or not value for value in members):
            raise ValueError(f"java.{key} 須為非空字串的陣列")
    for signature, implementation in settings.get("dispatch", {}).items():
        if not isinstance(implementation, str) or not implementation:
            raise ValueError(f"{signature} 的實作須使用完整 Java 方法簽章")
    for name, value in settings.get("accessors", {}).items():
        if not _accessor(value):
            raise ValueError(f"{name} 的 getter 映射須指定有效的欄位路徑與型別")
    for name, value in settings.get("wrappers", {}).items():
        if (not isinstance(value, dict) or not _path(value.get("path"))
                or type(value.get("argument")) is not int or value["argument"] < 0):
            raise ValueError(f"{name} 的回應包裝映射須指定有效的欄位路徑與參數位置")
    for name, value in settings.get("passthrough", {}).items():
        origin = value.get("input") if isinstance(value, dict) else None
        if origin != "receiver" and (type(origin) is not int or origin < 0):
            raise ValueError(f"{name} 的轉傳映射須指定 receiver 或非負的參數位置")
    for name, client in config.get("http_clients", {}).items():
        for method, value in client.get("response_methods", {}).items():
            if not method or not _accessor(value, transport=True):
                raise ValueError(f"{name} 的 {method} 回應方法映射須指定有效的欄位路徑")
