import io
import json
import os
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from apple import sign


class AppleSigning(unittest.TestCase):
    def setUp(self):
        self.env = dict(GITHUB_ACTIONS="true", GITHUB_REPOSITORY="thezensuite/bar-zen",
                        GITHUB_REPOSITORY_ID="1497761757", GITHUB_REF="refs/heads/main",
                        GITHUB_REF_PROTECTED="true", GITHUB_EVENT_NAME="workflow_dispatch",
                        RUNNER_ENVIRONMENT="github-hosted", GITHUB_SHA="b" * 40,
                        GITHUB_WORKFLOW_REF="thezensuite/bar-zen/.github/workflows/build.yml@refs/heads/main",
                        ZEN_OPERATION="rehearse", ZEN_EXPECTED_SHA="b" * 40, RUNNER_TEMP="/tmp",
                        ZEN_APPLE_ENVELOPE_V1="ciphertext", ZEN_APPLE_RELEASE_KEY_V1="key")
        self.values = dict(APPLE_P12_BASE64="YQ==", APPLE_P12_PASSWORD="fixture%1",
                           APPLE_TEAM_ID="QV4XXX873U", ASC_KEY_BASE64="Yg==", ASC_KEY_ID="0123456789",
                           ASC_ISSUER_ID="11111111-1111-1111-1111-111111111111")

    def test_product_and_workflow_identity(self):
        for repo, (identifier, product) in sign.PRODUCTS.items():
            env = dict(self.env, GITHUB_REPOSITORY=repo, GITHUB_REPOSITORY_ID=identifier,
                       GITHUB_WORKFLOW_REF=f"{repo}/.github/workflows/build.yml@refs/heads/main")
            if product == "LayoutZen":
                with self.assertRaises(ValueError):
                    sign.authorize(env)
            else:
                self.assertEqual(sign.authorize(env), ["ci/sign.sh"])
            env.update(GITHUB_WORKFLOW_REF=f"{repo}/.github/workflows/plugin.yml@refs/heads/main",
                       ZEN_PRODUCT=product)
            for key in ("ZEN_OPERATION", "ZEN_EXPECTED_SHA"):
                del env[key]
            for event in ("workflow_dispatch", "workflow_run"):
                env["GITHUB_EVENT_NAME"] = event
                self.assertEqual(sign.authorize(env), ["ci/sign.sh", "plugin"])
            for key in ("GITHUB_REF", "GITHUB_REF_PROTECTED", "RUNNER_ENVIRONMENT"):
                with self.subTest(product=product, key=key), self.assertRaises(ValueError):
                    sign.authorize({**env, key: "wrong"})
            for key in ("ZEN_PRODUCT", "GITHUB_WORKFLOW_REF", "GITHUB_EVENT_NAME", "GITHUB_REPOSITORY_ID"):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    sign.authorize({**env, key: "wrong"})

    def test_fail_before_opening(self):
        for key in (*self.env, *sign.FIELDS, "SPARKLE_PRIVATE_KEY", "GH_TOKEN", "GITHUB_TOKEN"):
            if key == "RUNNER_TEMP":
                continue
            value = "" if key in (sign.KEY, sign.BOX) else "unexpected"
            with self.subTest(key=key), patch.dict(os.environ, {**self.env, key: value}, clear=True), \
                    patch.object(sign.subprocess, "check_output") as reader:
                with self.assertRaises(ValueError):
                    sign.main()
                reader.assert_not_called()

    def test_reject_invalid_plaintext(self):
        for values in ({}, {**self.values, "extra": "x"}, {**self.values, "APPLE_TEAM_ID": "other"},
                       {**self.values, "ASC_KEY_BASE64": "!!!"}, {**self.values, "APPLE_P12_PASSWORD": "x\ny"}):
            with patch.object(sign.subprocess, "check_output", return_value=json.dumps(values)), \
                    self.assertRaises(ValueError):
                sign.credentials(self.env, "reader")

    def test_only_unwrapped_fields_reach_signer(self):
        output = io.StringIO()
        with patch.dict(os.environ, self.env, clear=True), redirect_stdout(output), \
                patch.object(sign.subprocess, "check_output", return_value=json.dumps(self.values)), \
                patch.object(os, "execve") as run:
            sign.main()
        expected = {**self.env, **self.values}
        del expected[sign.KEY], expected[sign.BOX]
        run.assert_called_once_with("ci/sign.sh", ["ci/sign.sh"], expected)
        self.assertEqual(output.getvalue().count("::add-mask::"), len(self.values))
        self.assertIn("fixture%251", output.getvalue())

    def test_action_scope(self):
        action = Path("apple/action.yml").read_text()
        compile_step, sign_step = action.split("    - name: Sign and notarize")
        self.assertNotIn("inputs.", compile_step)
        self.assertIn("AppleEnvelope.swift", compile_step)
        self.assertIn("inputs.envelope", sign_step)
        self.assertIn("inputs.release-key", sign_step)
        self.assertIn('python3 -IB "$GITHUB_ACTION_PATH/sign.py"', sign_step)
        self.assertNotIn("secrets.", action)


if __name__ == "__main__":
    unittest.main()
