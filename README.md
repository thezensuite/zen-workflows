# Zen Workflows

Versioned GitHub Actions for Zen Suite. Pin both entry points to the same reviewed commit SHA. This repository does not hold product credentials.

- `app-ci` is a composite action for a checked out app. The caller retains its required check names, platform matrix, snapshots, and artifact policy. Inputs are the expected macOS major and architecture.
- `.github/workflows/release.yml` runs only via a caller's manual dispatch on main. The caller provides the exact commit, previous tag, bump and operation. Rehearsal builds on a clean Mac. A second Mac verifies the archive, signs, notarizes, staples, checks Gatekeeper and signs Sparkle. Only this job uses the caller's release environment.
- Publishing requires the successful rehearsal run ID. The Ubuntu job promotes its immutable artifact after checking the source run, signed manifest, current protected main, latest tag and draft assets. No second build is necessary. Never load artifacts from pull requests into the release jobs.

## Signing

The caller explicitly passes the encrypted organization secret `ZEN_APPLE_ENVELOPE_V1` and both environment secret names. [GitHub requires the caller to forward each secret by name](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows), including keys stored only in an environment. The signing job reads `ZEN_APPLE_RELEASE_KEY_V1` and the product's own `SPARKLE_PRIVATE_KEY` from the protected `release` environment in separate steps. Never use `secrets: inherit`.

The `apple` action checks the repository name and ID, protected main, workflow and event before opening the Apple identity. Standalone signing requires an exact rehearsal SHA. Plugin signing uses the same action with `directory: sdk` and the matching product name. The application and SDK provide their own `ci/sign.sh`. Never expose Apple fields through step outputs, environment files or command arguments.

ShelfZen uses only standalone signing. LayoutZen uses this action only for its plugin. The three original utilities use both entry points. Add the numeric repository ID and test only the intended entry points before enrolling another product.

When changing the action, commit it first, pin that revision in the reusable workflow and plugin callers, and preserve the pinned commit in main history. Exercise both paths with fixtures before enrollment.

Use `python3 -B -m unittest discover` and actionlint before changing the contract. Exercise each new pin through a consumer PR, then a nonpublishing rehearsal. Do not use moving branches as consumer references.

SPDX-License-Identifier: GPL-3.0-only

## Main automation and test recovery

Pin the automation action by full commit in a dedicated automation.yml workflow.
Use the protected main branch and a GitHub-hosted Ubuntu runner. The action
uses repository metadata only. It never checks out a pull request, reads a
signing secret or dispatches publication. Product pushes request a rehearsal
of the exact commit. Check the resulting signing run, not just the dispatcher.
Manual publication requires the successful rehearsal ID and current main.

Recovery is limited to the first attempt of the macOS build workflow on a
current same-repository PR or a supported main test push. Every failed job
must be an allowed matrix test with no runner, no steps and the exact hosted
runner acquisition annotation. Other failures require inspection. Never
automatically retry a signing, notarization, plugin or publication job.
