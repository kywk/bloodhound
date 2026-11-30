"""Bloodhound command-line entrypoint."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from dogstack.snapshot import read_json

from .analysis import analyze
from .extractor import extract_java


def _scope(path: Path) -> dict[str, dict | None]:
    entries = read_json(path)
    if not isinstance(entries, dict):
        raise ValueError("scope 必須是快照識別碼對應 JSON 路徑或 null 的物件")
    snapshots = {}
    for handle, reference in entries.items():
        if reference is not None and (not isinstance(reference, str) or not reference):
            raise ValueError(f"快照 {handle!r} 的路徑須為非空字串或 null")
        snapshots[handle] = read_json(path.parent / reference) if reference is not None else None
    return snapshots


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
    extract = commands.add_parser("extract", help="產生 Dogstack v1 快照")
    extract.add_argument("--repo-root", type=Path, default=Path.cwd())
    extract.add_argument("--config", type=Path, required=True)
    extract.add_argument("--java-config", type=Path,
                         help="依儲存庫識別碼選用外部 Java 映射設定")
    extract.add_argument("--snapshot", required=True)
    extract.add_argument("--commit", required=True)
    extract.add_argument("--output", "-o", type=Path)
    check = commands.add_parser("analyze", help="依指定版本反查欄位影響")
    check.add_argument("--scope", type=Path, required=True)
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
            report = analyze(_scope(args.scope), read_json(args.change), model_available=args.model_available,
                             max_depth=args.max_depth, max_paths=args.max_paths)
        _output(report, args.output)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"bloodhound {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
