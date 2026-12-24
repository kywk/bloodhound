"""Build and activate an immutable Bloodhound release on a single host."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
BINARY = "bloodhound"
FILES = ("adapters/knowledge.py", "adapters/ci_evidence.py", "adapters/internals.py",
         "fixtures/go-demo/catalog.json", "fixtures/go-demo/internals.json",
         "docs/examples/site.example.json", "docs/examples/ci/backend.sh", "docs/examples/ci/frontend.sh",
         "docs/examples/ci/pipeline.py", "docs/examples/ci/service_index.py",
         "docs/examples/ci/incident_java.py", "docs/examples/ci/incident_links.py",
         "docs/examples/ci/record_deployment.py", "docs/examples/ci/llm_gateway.py")


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def inventory(directory):
    expected = {BINARY, *FILES}
    found = set()
    for path in directory.rglob("*"):
        if path.is_symlink():
            raise ValueError("release must not contain symbolic links")
        if path.is_file() and path != directory / "release.json":
            found.add(str(path.relative_to(directory)))
    if found != expected:
        raise ValueError("unexpected release contents")
    return {name: digest(directory / name) for name in sorted(expected)}


def build(output, commit):
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise ValueError("use a fresh build directory")
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "dist"
        stage.mkdir()
        subprocess.run(["go", "build", "-trimpath", "-o", stage / BINARY, "."], check=True, cwd=ROOT)
        for name in FILES:
            (stage / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, stage / name)
            (stage / name).chmod(0o755 if name.endswith(".sh") or name.endswith("llm_gateway.py") else 0o644)
        manifest = {"commit": commit, "sha256": inventory(stage)}
        (stage / "release.json").write_text(json.dumps(manifest, indent=2) + "\n")
        stage.rename(output)


def verify(directory, commit):
    actual = inventory(directory)
    if json.loads((directory / "release.json").read_bytes()) != {"commit": commit, "sha256": actual}:
        raise ValueError("release commit or file checksum mismatch")


def deploy(directory, commit, base, activate):
    if not base.is_absolute() or not activate.is_absolute() or not os.access(activate, os.X_OK):
        raise ValueError("configure absolute BH_RELEASE_ROOT and executable BH_ACTIVATE")
    verify(directory, commit)
    releases = base / "releases"
    releases.mkdir(mode=0o755, parents=True, exist_ok=True)
    target = releases / commit
    current = base / "current"
    previous = current.resolve(strict=True) if current.is_symlink() else None
    if previous and previous.parent != releases.resolve():
        raise ValueError("current release is outside this site's releases")
    if target.is_symlink() or (current.exists() and not previous):
        raise ValueError("unexpected release target")
    with tempfile.TemporaryDirectory(dir=base) as temp:
        stage = Path(temp) / "new"
        if not target.exists():
            shutil.copytree(directory, stage)
            verify(stage, commit)
            for path in (stage, *stage.rglob("*")):
                executable = path.is_dir() or path.name == BINARY or path.suffix == ".sh" or path.name == "llm_gateway.py"
                path.chmod(0o755 if executable else 0o644)
            stage.rename(target)
        verify(target, commit)

        def switch(path):
            stage.symlink_to(path, target_is_directory=True)
            stage.replace(current)
            # Site-owned hook restarts the service and must verify readiness.
            subprocess.run([activate, path], check=True, timeout=120)

        try:
            switch(target)
        except (OSError, subprocess.SubprocessError):
            if previous:
                switch(previous)
            elif current.is_symlink() and current.resolve() == target.resolve():
                current.unlink()
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", choices=("build", "verify", "deploy"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("commit")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", args.commit):
        parser.error("expected full lowercase Git commit")
    if args.job == "deploy":
        deploy(args.directory, args.commit, Path(os.environ["BH_RELEASE_ROOT"]), Path(os.environ["BH_ACTIVATE"]))
    elif args.job == "build":
        build(args.directory, args.commit)
    else:
        verify(args.directory, args.commit)
    print(f"{args.job} complete for {args.commit}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"release failed: {error}")
