# Zen Workflows

Versioned GitHub Actions for Zen Suite. Pin both entry points to the same reviewed commit SHA. This repository does not hold product credentials.

- `app-ci` is a composite action for a checked out app. The caller retains its required check names, platform matrix, snapshots, and artifact policy. Inputs are the expected macOS major and architecture.
- `.github/workflows/release.yml` runs only via a caller's manual dispatch on main. The caller provides the exact commit, previous tag, bump and operation. Rehearsal builds on a clean Mac. A second Mac verifies the archive, signs, notarizes, staples, checks Gatekeeper and signs Sparkle. Only this job uses the caller's release environment.
- Publishing requires the successful rehearsal run ID. The Ubuntu job promotes its immutable artifact after checking the source run, signed manifest, current protected main, latest tag and draft assets. No second build is necessary. Never load artifacts from pull requests into the release jobs.

Use `python3 -B test_contracts.py` and actionlint before changing the contract. Exercise each new pin through a consumer PR, then a nonpublishing rehearsal. Do not use moving branches as consumer references.

SPDX-License-Identifier: GPL-3.0-only
