"""Regression coverage for the context compactor's offline validation script."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ContextCompactorValidationTests(unittest.TestCase):
    def test_offline_validator_passes_without_external_services(self):
        result = subprocess.run(
            ["python3", "scripts/validate-context-compactor.py"],
            cwd=ROOT, text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("context compactor validation passed", result.stdout)


if __name__ == "__main__":
    unittest.main()
