"""Check public guides, CLI option coverage and GitLab job scripts offline."""
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / "docs/examples/ci"
PAGES = [*ROOT.glob("*.md"), *(ROOT / ".agent-rules").glob("*.md")]
for folder in ("docs", "adapters", "fixtures", "ci", "tests"):
    PAGES.extend((ROOT / folder).rglob("*.md"))


def yaml(text):
    result = subprocess.run(["ruby", "-ryaml", "-rjson", "-e",
                             "puts JSON.generate(YAML.safe_load(STDIN.read))"],
                            input=text, text=True, capture_output=True, check=True)
    return json.loads(result.stdout)


def shell(text):
    subprocess.run(["sh", "-n"], input=text, text=True, check=True)


def anchor(heading):
    return re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-")


def check_link(page, raw):
    if "://" in raw or raw.startswith("mailto:"):
        return
    path, _, fragment = unquote(raw).partition("#")
    dest = (page.parent / path).resolve() if path else page
    if not dest.is_relative_to(ROOT) or not dest.exists():
        raise ValueError(f"{page}: unresolved {raw}")
    if fragment:
        lines = dest.read_text().splitlines()
        if re.fullmatch(r"L[1-9][0-9]*", fragment):
            if int(fragment[1:]) <= len(lines):
                return
        elif fragment in {anchor(line.lstrip("# ")) for line in lines if line.startswith("#")}:
            return
        raise ValueError(f"{page}: invalid anchor {raw}")


def check_page(page):
    text = page.read_text()
    if text.count("```") % 2:
        raise ValueError(f"{page}: unbalanced fence")
    for lang, body in re.findall(r"^```(\w+)\n(.*?)^```", text, re.M | re.S):
        if lang == "json":
            json.loads(body)
        elif lang == "yaml":
            yaml(body)
        elif lang == "sh":
            shell(body)
        elif lang in {"js", "ts"}:
            # Current Nuxt examples use the JavaScript subset of TypeScript.
            subprocess.run(["node", "--input-type=module", "--check"], input=body, text=True, check=True)
        elif lang not in {"text", "mermaid"}:
            raise ValueError(f"{page}: missing checker for {lang}")
    for link in re.findall(r"\]\(([^)]+)\)", text):
        check_link(page, link)


def check_jobs():
    for path in (ROOT / ".gitlab-ci.yml", CI / "gitlab-ci.yml"):
        config = yaml(path.read_text())
        for job, details in config.items():
            if job == "stages":
                continue
            if not isinstance(details["script"], list) or not details["script"]:
                raise ValueError(f"invalid script for {job}")
            for command in details["script"]:
                shell(command)
    for path in [*(ROOT / "ci").glob("*.sh"), *CI.glob("*.sh")]:
        shell(path.read_text())
    for path in [*CI.glob("*.py"), *(ROOT / "ci").glob("*.py")]:
        compile(path.read_text(), str(path), "exec")
    guide = (CI / "README.md").read_text()
    for script in ("service_index.py", "record_deployment.py"):
        for flag in re.findall(r'add_argument\("(--[a-z-]+)"', (CI / script).read_text()):
            if flag not in guide:
                raise ValueError(f"undocumented {flag} in {script}")
    for key in set(re.findall(r'"(BH_[A-Z_]+)"', (CI / "pipeline.py").read_text())):
        if not key.endswith("_") and key not in guide:
            raise ValueError(f"undocumented {key}")


if __name__ == "__main__":
    for page in PAGES:
        check_page(page)
    check_jobs()
    print(f"Checked {len(PAGES)} Markdown files and both GitLab pipelines.")
