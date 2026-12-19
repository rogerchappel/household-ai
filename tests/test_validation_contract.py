"""Regression tests for the offline validation scripts and their CI wiring."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ValidationContractTests(unittest.TestCase):
    def test_repository_validator_accepts_current_checkout(self):
        result = subprocess.run(
            ["bash", "scripts/validate-repository.sh"], cwd=ROOT,
            text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("repository validation passed", result.stdout)

    def test_repository_validator_fails_when_required_file_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            # A temporary git worktree exercises the real script without
            # modifying or deleting anything in this checkout.
            subprocess.run(["git", "worktree", "add", "--detach", temp, "HEAD"],
                           cwd=ROOT, check=True, capture_output=True, text=True)
            try:
                (Path(temp) / "README.md").unlink()
                result = subprocess.run(
                    ["bash", "scripts/validate-repository.sh"], cwd=temp,
                    text=True, capture_output=True, check=False,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("required file missing: README.md", result.stderr)
            finally:
                subprocess.run(["git", "worktree", "remove", "--force", temp],
                               cwd=ROOT, check=True, capture_output=True, text=True)

    def test_ci_runs_repository_test_suite_on_pull_requests(self):
        workflow = (ROOT / ".github/workflows/validate.yml").read_text(encoding="utf-8")
        self.assertIn("  pull_request:", workflow)
        self.assertIn("python3 -m unittest discover -s tests -v", workflow)


if __name__ == "__main__":
    unittest.main()
