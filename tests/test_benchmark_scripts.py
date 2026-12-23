import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class BenchmarkScriptPreflightTests(unittest.TestCase):
    def run_script(self, name, *args):
        return subprocess.run(
            ["bash", str(ROOT / "benchmarks" / name), *map(str, args)],
            text=True, capture_output=True, check=False,
        )

    def test_help_does_not_start_workload(self):
        for script in ("benchmark-llama.sh", "benchmark-mlx.sh"):
            with self.subTest(script=script):
                result = self.run_script(script, "--help")
                self.assertEqual(result.returncode, 0)
                self.assertIn("Usage:", result.stdout)

    def test_unknown_option_is_rejected(self):
        for script in ("benchmark-llama.sh", "benchmark-mlx.sh"):
            with self.subTest(script=script):
                result = self.run_script(script, "--not-an-option")
                self.assertEqual(result.returncode, 2)
                self.assertIn("unknown option", result.stderr)

    def test_missing_required_arguments_are_rejected(self):
        for script in ("benchmark-llama.sh", "benchmark-mlx.sh"):
            with self.subTest(script=script):
                result = self.run_script(script)
                self.assertEqual(result.returncode, 2)
                self.assertIn("Usage:", result.stderr)

    def test_invalid_label_fails_before_creating_results(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "fake-binary"
            binary.touch()
            binary.chmod(0o755)
            model = Path(directory) / "model.gguf"
            model.touch()
            results = Path(directory) / "results"
            result = self.run_script(
                "benchmark-llama.sh", "--binary", binary, "--model", model,
                "--label", "bad/label", "--results-dir", results,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("label may contain only", result.stderr)
            self.assertFalse(results.exists())

    def test_missing_binary_and_model_are_preflight_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            results = Path(directory) / "results"
            llama = self.run_script(
                "benchmark-llama.sh", "--binary", Path(directory) / "absent",
                "--model", Path(directory) / "model", "--label", "safe",
                "--results-dir", results,
            )
            self.assertEqual(llama.returncode, 1)
            self.assertIn("not executable", llama.stderr)
            mlx = self.run_script(
                "benchmark-mlx.sh", "--python", Path("/usr/bin/true"),
                "--model-dir", Path(directory) / "absent", "--label", "safe",
                "--results-dir", results,
            )
            self.assertEqual(mlx.returncode, 1)
            self.assertIn("model directory is incomplete", mlx.stderr)
            self.assertFalse(results.exists())

    def test_invalid_numeric_options_fail_before_creating_results(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "fake-binary"
            binary.touch()
            binary.chmod(0o755)
            model = Path(directory) / "model.gguf"
            model.touch()
            results = Path(directory) / "results"
            result = self.run_script(
                "benchmark-llama.sh", "--binary", binary, "--model", model,
                "--label", "safe", "--prompt", "zero", "--results-dir", results,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("non-negative integers", result.stderr)
            self.assertFalse(results.exists())


if __name__ == "__main__":
    unittest.main()
