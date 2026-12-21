import unittest
from unittest.mock import patch

from automation import control as c


class Control(unittest.TestCase):
    def setUp(self):
        self.api = patch.object(c, "api").start()
        patch.object(c, "report").start()
        self.addCleanup(patch.stopall)
        self.run_info = dict(id=7, event="pull_request", head_sha="a", status="completed", conclusion="failure",
                             head_repository=dict(full_name="thezensuite/bar-zen"), run_attempt=1,
                             pull_requests=[dict(number=5)], path=".github/workflows/build.yml")
        self.pr = dict(state="open", base=dict(ref="main"),
                       head=dict(sha="a", repo=self.run_info["head_repository"]))
        self.job = dict(name="test (macos-15, 15)", id=9, labels=["macos-15"], steps=[],
                        runner_id=0, runner_name="", conclusion="cancelled")
        self.notice = dict(annotation_level="failure", message=c.UNASSIGNED)

    def test_intel_recovery_only_for_enabled_products(self):
        job = dict(self.job, name="test (macos-26-intel, 26)", labels=["macos-26-intel"])
        for slug in ("bar-zen", "clipboard-zen", "layout-zen", "shelf-zen", "zen-suite"):
            self.assertTrue(c.eligible(slug, job, [self.notice]))
        self.assertFalse(c.eligible("zen-template", job, [self.notice]))

    def test_one_retry_for_lost_runner(self):
        self.api.side_effect = [self.pr, dict(jobs=[self.job], total_count=1), [self.notice], self.run_info, {}]
        c.recover("bar-zen", self.run_info)
        self.api.assert_called_with("actions/jobs/9/rerun", {})

    def test_protected_jobs_and_user_cancellations(self):
        for override in [dict(name="deliver / sign"), dict(steps=[{}]), dict(runner_id=42),
                         dict(runner_name="mac"), dict(labels=["self-hosted"]), dict(name="publish")]:
            self.assertFalse(c.eligible("bar-zen", dict(self.job, **override), [self.notice]))
        for notes in [[], [dict(self.notice, message="Process completed with exit code 1")]]:
            self.assertFalse(c.eligible("bar-zen", self.job, notes))
        for override in [dict(event="workflow_dispatch"), dict(run_attempt=2), dict(path="release.yml"),
                         dict(head_repository=dict(full_name="fork/bar-zen"))]:
            c.recover("bar-zen", dict(self.run_info, **override))
        self.api.assert_not_called()

    def test_only_current_pr(self):
        self.api.return_value = dict(self.pr, state="closed")
        c.recover("bar-zen", self.run_info)
        self.api.assert_called_once_with("pulls/5")

    def test_no_publication_or_duplicate_dispatch(self):
        event = dict(ref="refs/heads/main", before="a"*40, after="b"*40)
        branch = dict(protected=True, commit=dict(sha=event["after"]))
        release = dict(tag_name="v0.1.0", draft=False, prerelease=False)
        diff = dict(status="ahead", files=[dict(filename="Sources/View.swift")])
        for slug in c.APPS:
            for count in [0, 1]:
                self.api.reset_mock()
                self.api.side_effect = [branch, diff, release, dict(sha="c"*40), diff, dict(total_count=count), {}]
                c.rehearse(slug, event, event["after"])
                writes = [call.args for call in self.api.call_args_list if len(call.args) > 1]
                self.assertEqual(len(writes), 1-count)
                if not count:
                    route, data = writes[0]
                    self.assertEqual(data["inputs"]["operation"], "rehearse")
                    self.assertEqual(data["inputs"]["expected_sha"], event["after"])
                    self.assertEqual(route.endswith("/release.yml/dispatches"), slug == "layout-zen")

    def test_infrastructure_and_renames(self):
        self.assertFalse(c.product([dict(filename=f) for f in ["ci/test.py", ".github/a", "README.md", "Tests/t"]]))
        self.assertTrue(c.product([dict(filename="README.md", previous_filename="Sources/A.swift")]))
        with self.assertRaises(ValueError):
            c.product([dict(filename="x")] * 300)
