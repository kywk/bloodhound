"""Run the Bloodhound report on the local loopback interface."""

import argparse
import json
import math
from pathlib import Path
import shlex
import sys

from . import demo
from .adapter import DeploymentScope, SnapshotAdapter, load_catalog
from .evidence import ExcerptGrants
from .explanation import CommandModel
from .server import ReportApplication, ReportServer


def main():
    parser = argparse.ArgumentParser(description="Bloodhound API 欄位影響報告")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="重播公開合成 Java 快照")
    source.add_argument("--scope", type=Path, help="此讀者可讀的快照範圍 JSON")
    parser.add_argument("--deployments", type=Path, help="可讀部署環境與時間的快照清單")
    parser.add_argument("--grants", type=Path, help="允許提供給模型的證據節錄 JSON")
    parser.add_argument("--model-command", help="讀寫 JSON 的模型命令，省略即停用")
    parser.add_argument("--model-timeout", type=float, default=5.0, help="單次模型呼叫的秒數")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("--port 須介於 0 和 65535。")
    if not math.isfinite(args.model_timeout) or args.model_timeout <= 0:
        parser.error("--model-timeout 須為正秒數。")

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
        grants = ExcerptGrants.load(args.grants) if args.grants else ExcerptGrants()
        model = None
        if args.model_command is not None:
            argv = shlex.split(args.model_command)
            if not argv:
                raise ValueError("--model-command 須包含可執行命令。")
            model = CommandModel(argv, args.model_timeout)
        app = ReportApplication(
            SnapshotAdapter(snapshots, analyze, deployments), grants=grants, model=model,
            defaults=demo.DEFAULTS if args.demo else None, demo=args.demo,
        )
        server = ReportServer(args.port, app)
    except (ImportError, OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"Bloodhound 啟動失敗。{error}\n")

    with server:
        print(f"Bloodhound · http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
