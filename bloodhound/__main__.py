"""Bloodhound command-line entrypoint."""

import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from dogstack.snapshot import read_json
from psycopg import Error as StoreError

from bloodhound_report.adapter import DogstackAdapter, Selection, parse_instant

from .extractor import extract_java
from .knowledge import reader_from_grant


def _output(value: dict, path: Path | None) -> None:
    payload = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if path is None or path == Path("-"):
        sys.stdout.write(payload)
        return
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(payload)
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="擷取 Java 欄位證據並分析 API 變更影響")
    commands = parser.add_subparsers(dest="command", required=True)
    extract = commands.add_parser("extract", help="產生 Dogstack v2 快照")
    extract.add_argument("--repo-root", type=Path, default=Path.cwd())
    extract.add_argument("--config", type=Path, required=True)
    extract.add_argument("--java-config", type=Path,
                         help="依儲存庫識別碼選用外部 Java 映射設定")
    extract.add_argument("--snapshot", required=True)
    extract.add_argument("--commit", required=True)
    extract.add_argument("--output", "-o", type=Path)
    check = commands.add_parser("analyze", help="依指定版本反查欄位影響")
    scope = check.add_mutually_exclusive_group(required=True)
    scope.add_argument("--snapshot", action="append", help="服務或服務@完整 commit，可重複指定")
    scope.add_argument("--environment", help="部署環境，須一併指定 --at")
    check.add_argument("--at", type=parse_instant)
    check.add_argument("--service", action="append", default=[], help="部署查詢的服務，可重複指定")
    check.add_argument("--consumer", required=True)
    check.add_argument("--grant", type=Path, required=True, help="宿主驗證後的 Corgi 授權 metadata")
    check.add_argument("--change", type=Path, required=True)
    check.add_argument("--model-available", action="store_true")
    check.add_argument("--max-depth", type=int, default=16)
    check.add_argument("--max-paths", type=int, default=1000)
    check.add_argument("--output", "-o", type=Path)
    args = parser.parse_args()

    try:
        if args.command == "extract":
            report = extract_java(args.repo_root, read_json(args.config), args.snapshot,
                                  commit=args.commit, bindings=args.java_config)
        else:
            if (args.environment is None) != (args.at is None):
                parser.error("--environment 與 --at 須一併指定。")
            adapter = DogstackAdapter(
                services=args.service, dsn=os.environ["BLOODHOUND_DSN"],
                identity=reader_from_grant(read_json(args.grant), args.consumer),
            )
            selection = Selection(tuple(args.snapshot or ()), args.environment, args.at)
            report = adapter.analyze(
                selection, read_json(args.change), model_available=args.model_available,
                max_depth=args.max_depth, max_paths=args.max_paths,
            )
        _output(report, args.output)
    except (OSError, ValueError, KeyError, TypeError, StoreError) as error:
        print(f"bloodhound {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
