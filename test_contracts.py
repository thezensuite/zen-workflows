import re
import unittest
from pathlib import Path


class Contracts(unittest.TestCase):
    def setUp(self):
        self.workflow = Path(".github/workflows/release.yml").read_text()
        self.prepare, rest = self.workflow.split("\n  sign:\n")
        self.sign, self.publish = rest.split("\n  publish:\n")

    def test_permissions(self):
        self.assertNotIn("contents: write", self.prepare + self.sign)
        self.assertIn("environment: release", self.sign)
        self.assertNotIn("secrets.", self.prepare + self.publish)
        self.assertEqual(re.findall(r"secrets\.(\w+)", self.sign),
                         ["ZEN_APPLE_ENVELOPE_V1", "ZEN_APPLE_RELEASE_KEY_V1", "SPARKLE_PRIVATE_KEY"])
        self.assertNotIn("APPLE_P12_", self.workflow)
        self.assertNotIn("ASC_", self.workflow)
        self.assertNotIn("secrets: inherit", self.workflow)
        apple, feed = self.sign.split("      - name: Sign and verify the update")
        self.assertNotIn("SPARKLE_PRIVATE_KEY", apple)
        self.assertNotIn("ZEN_APPLE_", feed)
        self.assertIn("thezensuite/zen-workflows/apple@", apple)
        self.assertIn("contents: write", self.publish)
        self.assertEqual(self.workflow.count("environment: release"), 1)

    def test_require_all_three_names_from_callers(self):
        declarations = self.workflow.split("    secrets:\n")[1].split("    inputs:\n")[0]
        self.assertEqual(re.findall(r"^      (\w+):\n        required: true$", declarations, re.M),
                         ["ZEN_APPLE_ENVELOPE_V1", "ZEN_APPLE_RELEASE_KEY_V1", "SPARKLE_PRIVATE_KEY"])
        self.assertNotIn("required: false", declarations)

    def test_no_automatic_release(self):
        for job in (self.prepare, self.publish):
            for guard in ("workflow_dispatch", "refs/heads/main", "github.sha == inputs.expected_sha"):
                self.assertIn(guard, job)
        self.assertIn("inputs.operation == 'rehearse'", self.prepare)
        self.assertIn("inputs.operation == 'publish'", self.publish)
        self.assertIn("ci/delivery.py promotion", self.publish)
        self.assertNotIn("ci/delivery.py publish", self.prepare + self.sign)

    def test_retries(self):
        self.assertIn("steps.upload.outputs.artifact-id", self.prepare)
        self.assertIn("needs.prepare.outputs.artifact", self.sign)
        self.assertIn("needs.prepare.outputs.digest", self.sign)
        self.assertIn("steps.source.outputs.artifact", self.publish)
        self.assertIn("steps.source.outputs.digest", self.publish)
        self.assertIn("run-id: ${{ inputs.rehearsal }}", self.publish)
        self.assertEqual(self.workflow.count("retention-days: 7"), 2)
        self.assertLess(self.sign.index("before-sign"), self.sign.index("thezensuite/zen-workflows/apple@"))

    def test_native_and_universal_products(self):
        import subprocess
        import textwrap
        step = Path("app-ci/action.yml").read_text().split("        product=$(plutil")[-1]
        branch = textwrap.dedent(step[step.index("\n"):step.index('        app="')])
        for name in ("SwitchZen", "CmdVZen", "ClipboardZen", "BarZen"):
            script = ('set -eu\nproduct=$1\n' + branch.replace("./build.sh", "echo build").replace(
                "cd dist", "echo dist") + 'echo "${arches[*]}"')
            result = subprocess.check_output(["bash", "-c", script, "test", name], text=True)
            if name == "SwitchZen":
                self.assertEqual(result, "build dev\ndist/dev\narm64 x86_64\n")
            else:
                self.assertEqual(result, "build\ndist\n" + subprocess.getoutput("uname -m") + "\n")
        self.assertIn('test "$target" = "$minimum"', step)

    def test_pins(self):
        for f in Path(".github/workflows").glob("*.yml"):
            for ref in re.findall(r"uses: (\S+)", f.read_text()):
                self.assertRegex(ref, r"@[a-f0-9]{40}$")
        ci = Path("app-ci/action.yml").read_text()
        self.assertNotIn("secrets.", ci)
        self.assertIn("swift test -c release", ci)


if __name__ == "__main__":
    unittest.main()
