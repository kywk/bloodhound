"""Run the Bloodhound report on the local loopback interface."""

import argparse
from contextlib import nullcontext
import json
import math
from pathlib import Path
import shlex
import sqlite3
import sys

from . import demo
from .access import FileAccess, load_tenants
from .adapter import DeploymentScope, SnapshotAdapter, load_catalog
from .background import Background, ResultDirectory
from .evidence import ExcerptGrants
from .explanation import CommandModel
from .gateway import gateway_url
from .job_store import JobStore
from .server import ReportApplication, ReportServer


def main():
    parser = argparse.ArgumentParser(description="Bloodhound API 欄位影響報告")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="重播公開合成 Java 快照")
    source.add_argument("--scope", type=Path, help="此讀者可讀的快照範圍 JSON")
    parser.add_argument("--deployments", type=Path, help="可讀部署環境與時間的快照清單")
    parser.add_argument("--grants", type=Path, help="允許提供給模型的證據節錄 JSON")
    parser.add_argument("--model-command", help="讀寫 JSON 的模型命令，省略即停用")
    parser.add_argument("--background-config", type=Path, help="站點權限與背景 Gateway 送件設定")
    parser.add_argument("--model-timeout", type=float, default=5.0, help="單次模型呼叫的秒數")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("--port 須介於 0 和 65535。")
    if not math.isfinite(args.model_timeout) or args.model_timeout <= 0:
        parser.error("--model-timeout 須為正秒數。")
    if args.background_config and (args.model_command is not None or args.grants):
        parser.error("--background-config 使用逐讀者授權，不能同時指定本機模型或授權檔。")

    # The analysis and contract modules can be loaded from separate read-only worktrees.
    sys.dont_write_bytecode = True
    try:
        from bloodhound.analysis import analyze

        deployments = ()
        if args.demo:
            snapshots, deployments = demo.load_demo()
        else:
            snapshots = load_catalog(args.scope)
        if args.deployments:
            deployments = tuple(
                DeploymentScope.from_json(record)
                for record in json.loads(args.deployments.read_text(encoding="utf-8"))
            )
        grants = ExcerptGrants.load(args.grants) if args.grants else None
        model = None
        if args.model_command is not None:
            argv = shlex.split(args.model_command)
            if not argv:
                raise ValueError("--model-command 須包含可執行命令。")
            model = CommandModel(argv, args.model_timeout)
        access = background = site_origin = None
        if args.background_config:
            settings = json.loads(args.background_config.read_text(encoding="utf-8"))
            root = args.background_config.parent
            enabled = settings["enabled"]
            if type(enabled) is not bool or not isinstance(settings["tenants"], dict):
                raise ValueError("背景設定須指定 enabled 布林值與租戶物件。")
            tenants = load_tenants(settings["tenants"], gateway_url(settings["gateway_url"]), enabled=enabled)
            access = FileAccess(root / settings["access_file"], tenants)
            background = Background(
                JobStore(root / settings["database"]), access,
                ResultDirectory(root / settings["result_directory"]), enabled=enabled,
            )
            site_origin = settings.get("site_origin")
        app = ReportApplication(
            SnapshotAdapter(snapshots, analyze, deployments), grants=grants, model=model,
            access=access, background=background,
            defaults=demo.DEFAULTS if args.demo else None, demo=args.demo,
        )
        server = ReportServer(args.port, app, site_origin=site_origin)
    except (ImportError, OSError, KeyError, TypeError, ValueError, sqlite3.Error) as error:
        parser.exit(2, f"Bloodhound 啟動失敗。{error}\n")

    worker = background.worker() if background is not None and background.enabled else nullcontext()
    with server, worker:
        print(f"Bloodhound · http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
