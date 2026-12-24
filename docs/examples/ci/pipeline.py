"""GitLab entry point for trusted service jobs. No site credentials required."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
# Services set up before Raggle was renamed still use DOGSTACK_ variables.
ENV = {"RAGGLE_" + k.removeprefix("DOGSTACK_"): v for k, v in os.environ.items() if k.startswith("DOGSTACK_")} | os.environ


def need(key):
    value = ENV.get(key, "")
    if not value.strip():
        raise ValueError(f"missing {key}")
    return value


def full_path(key):
    path = Path(need(key))
    if not path.is_absolute():
        raise ValueError(f"{key} requires an absolute path")
    return path.resolve()


def flag(key):
    value = ENV.get(key, "0")
    if value not in ("0", "1"):
        raise ValueError(f"{key} requires 0 or 1")
    return value == "1"


def run(script, *params, allow=(), dsn=""):
    # A checkout, indexer or proposal command should never inherit database credentials.
    keep = {"PATH", "HOME", "TMPDIR", "LANG", "PYTHONPATH", "PYTHONDONTWRITEBYTECODE",
            "XDG_CACHE_HOME", "SSL_CERT_FILE", "GIT_CONFIG_NOSYSTEM"}
    env = {k: v for k, v in ENV.items() if k in keep or k.startswith(allow)}
    if dsn:
        env["RAGGLE_DSN"] = need(dsn)
    subprocess.run([sys.executable, "-B", HERE / script, *params], check=True, env=env)


def record(service):
    args = ["--service", service]
    for name in ("environment", "artifact", "instance", "commit", "at"):
        option = "started-at" if name == "at" else name
        args.extend(("--" + option, need("DEPLOYED_" + name.upper())))
    for key, option in (("REMOVED_AT", "--ended-at"), ("DEPLOYED_RELEASE", "--release")):
        if ENV.get(key):
            args.extend((option, ENV[key]))
    run("record_deployment.py", *args, dsn="BH_CD_DSN")


def execute(job):
    service = need("RAGGLE_SERVICE")
    if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", service):
        raise ValueError("invalid RAGGLE_SERVICE")
    protected = ENV.get("CI_COMMIT_REF_PROTECTED") == "true"
    if job == "record":
        if not protected or ENV.get("CI_PIPELINE_SOURCE") == "merge_request_event":
            raise ValueError("deployment requires a protected ref")
        return record(service)

    source = need("CI_PIPELINE_SOURCE")
    mr = source == "merge_request_event" and need("CI_MERGE_REQUEST_SOURCE_PROJECT_ID") == need("CI_PROJECT_ID")
    release = source == "push" and protected and need("CI_COMMIT_BRANCH") == need("CI_DEFAULT_BRANCH")
    if not (release or mr and job == "index"):
        raise ValueError("job not permitted for this pipeline")
    framework = {"frontend": "nuxt", "backend": "spring"}.get(need("BH_PROFILE"))
    if not framework:
        raise ValueError("select frontend or backend")
    project = full_path("CI_PROJECT_DIR")
    root = (project / ENV.get("BH_SERVICE_DIR", ".")).resolve()
    if not root.is_relative_to(project) or not root.is_dir():
        raise ValueError("invalid service directory")
    sha, run_id = need("CI_COMMIT_SHA"), need("CI_JOB_ID")
    if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", sha) or not re.fullmatch("[0-9]+", run_id):
        raise ValueError("invalid GitLab commit or job ID")
    repo = ENV.get("BH_REPO") or need("CI_PROJECT_URL")
    args = ["--service", service, "--repo", repo, "--commit", sha]
    inputs = ["--root", root]
    for key, option in (("BH_CONFIG", "--config"), ("BH_JAVA_ROOT", "--java-root"), ("BH_OPENAPI", "--openapi")):
        if ENV.get(key):
            inputs += [option, ENV[key]]

    def invoke(action, dest, *extra, **env):
        run("service_index.py", framework, action, *args, "--bundle", dest, *extra, **env)

    if job == "index" and flag("BH_INCIDENT_INDEX"):
        inputs.append("--incidents")

    if mr and not ENV.get("BH_PREVIEW_ROOT"):
        if ENV.get("BH_PREVIEW_DSN"):
            raise ValueError("a preview reader requires BH_PREVIEW_ROOT")
        with tempfile.TemporaryDirectory() as temp:
            bundle = Path(temp) / "build"
            invoke("build", bundle, *inputs)
            invoke("verify", bundle)
        print("MR validated locally. No preview storage or database used.")
        return

    storage = full_path("BH_PREVIEW_ROOT" if mr else "BH_PRIVATE_ROOT")
    version = storage / service / sha
    if version.resolve() != version or storage.is_relative_to(project):
        raise ValueError("use dedicated private storage outside the checkout")
    bundle = version / run_id
    if job == "propose":
        return invoke("propose", version / "proposals" / run_id, *inputs,
                      "--agent", full_path("BH_AI_COMMAND"), allow=("BH_AI_",))
    if flag("BH_INCLUDE_SOURCES"):
        inputs.append("--include-sources")
    if ENV.get("BH_MAPPINGS"):
        inputs.extend(("--mappings", full_path("BH_MAPPINGS")))
    invoke("build", bundle, *inputs)
    if mr:
        if ENV.get("BH_PREVIEW_DSN"):
            invoke("preview", bundle, "--select", dsn="BH_PREVIEW_DSN")
        else:
            invoke("verify", bundle)
    else:
        extra = ["--skip-embed"] if flag("BH_SKIP_EMBED") else []
        invoke("release", bundle, "--select", *extra, dsn="RAGGLE_DSN", allow=("RAGGLE_EMBED_",))


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 2 or sys.argv[1] not in ("index", "propose", "record"):
        sys.exit("usage: pipeline.py index|propose|record")
    try:
        execute(sys.argv[1])
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
    except (OSError, ValueError) as error:
        sys.exit(f"CI configuration error: {error}")
