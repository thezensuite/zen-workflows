"""Trusted metadata only. Never check out, download or execute a PR payload."""
import json
import os
from pathlib import Path
import re
import subprocess

APPS = {"switch-zen": 1497762547, "bar-zen": 1497761757, "clipboard-zen": 1497760302,
        "layout-zen": 1500855103, "shelf-zen": 1501987909}
REPOS = {**APPS, "zen-suite": 1500789997, "zen-kit": 1497430018, "zen-template": 1497430288}
RUNNERS = {"macos-15": 15, "macos-26": 26, "xcode-27": 27}
INTEL = {"macos-15-intel": 15, "macos-26-intel": 26}
UNASSIGNED = "The job was not acquired by Runner of type hosted even after multiple attempts"


def require(value, message):
    if not value:
        raise ValueError(message)


def api(route, data=None):
    cmd = ["gh", "api", "repos/" + os.environ["GITHUB_REPOSITORY"] + "/" + route]
    if data is not None:
        cmd += ["--method", "POST", "--input", "-"]
    result = subprocess.run(cmd, input=json.dumps(data) if data is not None else None,
                            capture_output=True, text=True, timeout=45, check=True)
    return json.loads(result.stdout or "{}")


def report(text):
    print(text)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
        print(text, file=out)


def product(files):
    require(0 < len(files) < 300, "Missing or truncated diff. Review changes manually")
    paths = [f[k] for f in files for k in ("filename", "previous_filename") if k in f]
    return any(not p.startswith(("ci/", ".github/", "Tests/", "docs/"))
               and not p.lower().endswith(".md") for p in paths)


def rehearse(slug, event, sha):
    require(slug in APPS and event["ref"] == "refs/heads/main" and event["after"] == sha
            and not event.get("forced") and re.fullmatch("[0-9a-f]{40}", event["before"]),
            "Unexpected push")
    branch = api("branches/main")
    require(branch["protected"], "Unprotected main")
    if branch["commit"]["sha"] != sha:
        return report("Newer main already exists. No dispatch.")
    diff = api(f"compare/{event['before']}...{sha}")
    require(diff["status"] == "ahead", "Unexpected main history")
    if not product(diff["files"]):
        return report("No product changes in this push. No signing or publication.")
    release = api("releases/latest")
    tag = release["tag_name"]
    require(not release["draft"] and not release["prerelease"] and
            re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag), "Expected a stable release")
    source = api("commits/" + tag)["sha"]
    if source == sha:
        return report("Already published.")
    require(api(f"compare/{source}...{sha}")["status"] == "ahead", "Review release ancestry")
    workflow = "actions/workflows/" + ("release.yml" if slug == "layout-zen" else "build.yml")
    if api(workflow + "/runs?event=workflow_dispatch&head_sha=" + sha)["total_count"]:
        return report("Existing dispatch on this commit. Inspect Actions before any retry.")
    args = dict(operation="rehearse", previous=tag, expected_sha=sha)
    if slug != "layout-zen":
        args["bump"] = "patch"
    api(workflow + "/dispatches", dict(ref="main", inputs=args))
    report(f"Requested rehearsal of {sha} after {tag}. Check the signing run before manual publication.")


def eligible(slug, job, annotations):
    runners = {**RUNNERS, **INTEL} if slug in APPS or slug == "zen-suite" else RUNNERS
    label = job["labels"][0] if len(job["labels"]) == 1 else ""
    prefix = "verify" if slug == "switch-zen" else "test"
    failures = [a["message"] for a in annotations if a["annotation_level"] == "failure"]
    return (label in runners and job["name"] == f"{prefix} ({label}, {runners[label]})"
            and job["conclusion"] in ("failure", "cancelled") and not job["steps"]
            and not job.get("runner_id") and not job.get("runner_name")
            and len(annotations) < 100 and failures and all(m == UNASSIGNED for m in failures))


def recover(slug, run):
    repo = "thezensuite/" + slug
    if (run["path"] != ".github/workflows/build.yml" or run["run_attempt"] != 1
            or run["head_repository"]["full_name"] != repo or run["status"] != "completed"
            or run["conclusion"] not in ("failure", "cancelled")):
        return
    if run["event"] == "pull_request":
        if len(run["pull_requests"]) != 1:
            return
        pr = api("pulls/" + str(int(run["pull_requests"][0]["number"])))
        if (pr["state"] != "open" or pr["base"]["ref"] != "main"
                or pr["head"]["sha"] != run["head_sha"] or pr["head"]["repo"]["full_name"] != repo):
            return
    elif run["event"] == "push" and slug in ("zen-kit", "zen-suite") and run["head_branch"] == "main":
        if api("branches/main")["commit"]["sha"] != run["head_sha"]:
            return
    else:
        return
    route = "actions/runs/" + str(int(run["id"]))
    result = api(route + "/attempts/1/jobs?per_page=100")
    if len(result["jobs"]) != result["total_count"]:
        return
    failed = [j for j in result["jobs"] if j["conclusion"] not in ("success", "skipped")]
    if not failed:
        return
    for job in failed:
        annotations = api(f"check-runs/{int(job['id'])}/annotations?per_page=100")
        if not eligible(slug, job, annotations):
            return report("No recovery. Failure is not an unassigned hosted test runner.")
    fresh = api(route)
    if fresh["status"] != "completed" or fresh["run_attempt"] != 1:
        return
    # Rerun an individual cancelled job, never an entire workflow.
    target = f"actions/jobs/{int(failed[0]['id'])}/rerun" if len(failed) == 1 else route + "/rerun-failed-jobs"
    api(target, {})
    report(f"Requested one infrastructure retry for run {run['id']}. No release jobs are eligible.")


def main():
    env = os.environ
    slug = env["GITHUB_REPOSITORY"].removeprefix("thezensuite/")
    require(env["GITHUB_REPOSITORY"] == "thezensuite/" + slug and slug in REPOS
            and int(env["GITHUB_REPOSITORY_ID"]) == REPOS[slug] and env["GITHUB_REF"] == "refs/heads/main"
            and env["GITHUB_REF_PROTECTED"] == "true" and env["RUNNER_ENVIRONMENT"] == "github-hosted"
            and env["GITHUB_WORKFLOW_REF"] == f"thezensuite/{slug}/.github/workflows/automation.yml@refs/heads/main",
            "Untrusted automation context")
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text())
    if env["GITHUB_EVENT_NAME"] == "push":
        require(env["GITHUB_RUN_ATTEMPT"] == "1", "Review previous dispatch before retrying")
        rehearse(slug, event, env["GITHUB_SHA"])
    elif env["GITHUB_EVENT_NAME"] == "workflow_run":
        recover(slug, event["workflow_run"])


if __name__ == "__main__":
    main()
