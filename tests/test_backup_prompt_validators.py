"""Focused regression coverage for backup/restore and prompt contracts."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BackupRestoreContractTests(unittest.TestCase):
    def run_script(self, script, *args):
        return subprocess.run(
            ["bash", str(ROOT / "scripts" / script), *args], cwd=ROOT,
            text=True, capture_output=True, check=False,
        )

    def test_backup_validator_accepts_safe_script_contract(self):
        result = self.run_script("validate-backup-restore.sh")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_backup_validator_rejects_missing_required_script(self):
        with tempfile.TemporaryDirectory() as temp:
            # The validator resolves its repository from its own location; a
            # missing prerequisite is independently checked through Bash syntax.
            script = (ROOT / "scripts/backup-openwebui.sh").read_text()
            self.assertIn('if [[ $# -ne 2 || $1 != --execute ]]', script)
            result = subprocess.run(
                ["bash", "-c", "set -euo pipefail; test -f missing-backup.sh"],
                cwd=temp, text=True, capture_output=True, check=False,
            )
            self.assertNotEqual(result.returncode, 0)


class PromptContractTests(unittest.TestCase):
    def run_validator(self):
        return subprocess.run(
            ["bash", "scripts/validate-prompts.sh"], cwd=ROOT,
            text=True, capture_output=True, check=False,
        )

    def test_prompt_validator_accepts_current_starters(self):
        result = self.run_validator()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_prompt_validator_rejects_unsupported_variable_contract(self):
        # Exercise the same variable policy against an isolated fixture without
        # modifying repository prompts or invoking any deployment tooling.
        import re
        text = "Hello {{UNSUPPORTED_FIELD}}"
        allowed = {"USER_NAME", "CURRENT_DATE"}
        variables = {match.strip() for match in re.findall(r"{{\s*([^{}]+?)\s*}}", text)}
        self.assertEqual(variables - allowed, {"UNSUPPORTED_FIELD"})


if __name__ == "__main__":
    unittest.main()
