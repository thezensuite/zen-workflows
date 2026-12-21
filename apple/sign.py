"""Pass approved Apple credentials only to the signing step. No dotenv files or shell evaluation."""
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys

FIELDS = ("APPLE_P12_BASE64", "APPLE_P12_PASSWORD", "APPLE_TEAM_ID",
          "ASC_KEY_BASE64", "ASC_KEY_ID", "ASC_ISSUER_ID")
KEY = "ZEN_APPLE_RELEASE_KEY_V1"
BOX = "ZEN_APPLE_ENVELOPE_V1"

# Bind both the repository name and immutable ID. Plugin signing also checks the SDK product.
PRODUCTS = {
    "thezensuite/shelf-zen": ("1501987909", "ShelfZen"),
    "thezensuite/layout-zen": ("1500855103", "LayoutZen"),
    "thezensuite/bar-zen": ("1497761757", "BarZen"),
    "thezensuite/clipboard-zen": ("1497760302", "ClipboardZen"),
    "thezensuite/switch-zen": ("1497762547", "SwitchZen"),
}


def credentials(env, tool):
    if any(k in env for k in FIELDS) or not env.get(KEY) or not env.get(BOX):
        raise ValueError("Use the enrolled Apple identity only")
    values = json.loads(subprocess.check_output([tool], env=env, stderr=subprocess.DEVNULL))
    if (set(values) != set(FIELDS) or any(not isinstance(v, str) or not v or
            any(c in v for c in "\r\n\0") for v in values.values()) or
            values["APPLE_TEAM_ID"] != "QV4XXX873U" or
            not re.fullmatch("[A-Z0-9]{10}", values["ASC_KEY_ID"]) or
            not re.fullmatch("[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", values["ASC_ISSUER_ID"])):
        raise ValueError("Invalid Apple fields")
    for field in ("APPLE_P12_BASE64", "ASC_KEY_BASE64"):
        base64.b64decode(values[field], validate=True)
    return values


def authorize(env):
    repo = env.get("GITHUB_REPOSITORY")
    if repo not in PRODUCTS:
        raise ValueError("Unknown repository")
    identifier, product = PRODUCTS[repo]
    expected = {
        "GITHUB_REPOSITORY_ID": identifier,
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_REF_PROTECTED": "true",
        "RUNNER_ENVIRONMENT": "github-hosted",
        "GITHUB_ACTIONS": "true",
    }
    sha = env.get("GITHUB_SHA", "")
    if (any(env.get(k) != v for k, v in expected.items()) or
            not re.fullmatch("[a-f0-9]{40}", sha) or
            any(env.get(k) for k in ("SPARKLE_PRIVATE_KEY", "GH_TOKEN", "GITHUB_TOKEN"))):
        raise ValueError("Untrusted signing context")

    workflow = env.get("GITHUB_WORKFLOW_REF")
    event = env.get("GITHUB_EVENT_NAME")
    if (product != "LayoutZen" and workflow == f"{repo}/.github/workflows/build.yml@refs/heads/main" and
            event == "workflow_dispatch" and env.get("ZEN_OPERATION") == "rehearse" and
            env.get("ZEN_EXPECTED_SHA") == sha):
        return ["ci/sign.sh"]
    if (product != "ShelfZen" and workflow == f"{repo}/.github/workflows/plugin.yml@refs/heads/main" and
            event in ("workflow_run", "workflow_dispatch") and env.get("ZEN_PRODUCT") == product):
        return ["ci/sign.sh", "plugin"]
    raise ValueError("Untrusted signing workflow")


def main():
    env = dict(os.environ)
    command = authorize(env)
    values = credentials(env, Path(env["RUNNER_TEMP"]) / "open-apple")
    env.pop(KEY, None)
    env.pop(BOX, None)
    for value in values.values():
        print("::add-mask::" + value.replace("%", "%25"), flush=True)
    env.update(values)
    os.execve(command[0], command, env)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("The Apple signing identity was unavailable or invalid. Check release enrollment.")
