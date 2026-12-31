"""Check public guides, CLI option coverage and GitLab job scripts offline."""
import json
import os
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


def outline(text):
    """Headings, table rows and code blocks, in order."""
    marks = []
    fenced = False
    for line in text.splitlines():
        fence = re.match(r"\s*```(\w*)", line)
        if fence:
            fenced = not fenced
            if fenced:
                marks.append(fence.group(1))
        elif not fenced and re.match(r"#+ ", line):
            marks.append(line.split(" ")[0])
        elif not fenced and line.startswith("|"):
            marks.append(line.count(" | "))
    return marks


def untranslated(text):
    """Chinese left in English prose. Code, link targets and names of the language stay."""
    text = re.sub(r"^\s*```.*?^\s*```", "", text, flags=re.M | re.S)
    text = re.sub(r"`[^`\n]+`|\]\([^)]*\)|繁體中文", "", text)
    return re.search(r"[\u4e00-\u9fff]+", text)


def check_pairs():
    """English READMEs and docs/en have a Chinese original with the same outline."""
    pairs = [(page, page.with_name("README.zh-TW.md")) for page in PAGES if page.name == "README.md"]
    for page in (ROOT / "docs/en").rglob("*.md"):
        path = page.relative_to(ROOT / "docs/en")
        pairs.append((page, ROOT / path if path.name == "GLOSSARY.md" else ROOT / "docs" / path))
    for page in PAGES:
        if page.name == "README.zh-TW.md" and not page.with_name("README.md").exists():
            raise ValueError(f"{page}: missing README.md")
    for folder in ("guides", "requirements", "architecture"):
        for page in (ROOT / "docs" / folder).glob("*.md"):
            if not (ROOT / "docs/en" / folder / page.name).exists():
                raise ValueError(f"{page}: missing docs/en/{folder}/{page.name}")
    for english, chinese in pairs:
        if not chinese.exists():
            raise ValueError(f"{english}: missing {chinese.relative_to(ROOT)}")
        for page, other, label in ((english, chinese, "[繁體中文]"), (chinese, english, "[English]")):
            link = f"{label}({os.path.relpath(other, page.parent)})"
            if link not in page.read_text():
                raise ValueError(f"{page}: missing {link}")
        left = untranslated(english.read_text().split("## Names in both languages")[0])
        if left:
            raise ValueError(f"{english}: not translated: {left.group()}")
        if outline(english.read_text()) != outline(chinese.read_text()):
            raise ValueError(f"{english}: headings, tables or code blocks differ from {chinese.relative_to(ROOT)}")
    return len(pairs)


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
    for name in ("README.md", "README.zh-TW.md"):
        check_guide((CI / name).read_text())


def check_guide(guide):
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
    pairs = check_pairs()
    check_jobs()
    print(f"Checked {len(PAGES)} Markdown files, {pairs} translations and both GitLab pipelines.")
