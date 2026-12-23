import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class CliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def fixture(self, name, content):
        path = Path(self.temp.name) / name
        path.write_text(content, encoding="utf-8")
        return str(path)

    def run_cli(self, *args, code=0):
        proc = subprocess.run([sys.executable, str(ROOT / "etl_tools.py"), *args],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, code, proc.stderr)
        return json.loads(proc.stdout) if proc.stdout else proc.stderr

    def test_runtime(self):
        path = self.fixture("run.csv", "JOBNAME,STATUS,REPLAYDATE,LOGDATE\n"
                            "job_a,end,2026-01-01 12:00:00,2026-01-01 12:01:05\n"
                            "job_b,running,2026-01-01 12:00:00,2026-01-01 12:00:01\n")
        out = self.run_cli("runtime", path, "--now", "2026-01-01 12:01:41",
                           "--threshold-seconds", "100")
        self.assertEqual([v["elapsed_seconds"] for v in out["jobs"]], [65, 101])
        self.assertEqual([v["threshold_exceeded"] for v in out["jobs"]], [False, True])
        self.run_cli("runtime", path, code=2)

    def test_negative_duration(self):
        path = self.fixture("run.csv", "JOBNAME,STATUS,REPLAYDATE,LOGDATE\n"
                            "job_a,end,2026-01-01 12:00:00,2026-01-01 11:00:00\n")
        self.assertIn("Negative elapsed", self.run_cli("runtime", path, code=2))

    def test_reconcile_mismatches(self):
        a = self.fixture("a.csv", "id,value\n1,a\n2,b\n3,c\n")
        b = self.fixture("b.csv", "value,id\nb,2\nz,3\nq,4\n")
        out = self.run_cli("reconcile", a, b, "--key", "id", code=1)
        self.assertEqual(out, {"source_rows": 3, "target_rows": 3,
                               "matched_rows": 1, "changed_rows": 1,
                               "missing_in_target": 1, "extra_in_target": 1})

    def test_reconcile_identical(self):
        a = self.fixture("a.csv", "id,value\n1,\"a,b\"\n")
        b = self.fixture("b.csv", "value,id\n\"a,b\",1\n")
        self.assertEqual(self.run_cli("reconcile", a, b, "--key", "id")["matched_rows"], 1)

    def test_duplicate_key(self):
        a = self.fixture("a.csv", "id,value\n1,a\n1,b\n")
        self.assertIn("Duplicate key", self.run_cli("reconcile", a, a, "--key", "id", code=2))

    def test_bad_csv(self):
        a = self.fixture("a.csv", "id,value\n1\n")
        self.assertIn("Malformed", self.run_cli("reconcile", a, a, "--key", "id", code=2))

    def test_log_levels(self):
        path = self.fixture("app.log", "[INFO] hello\n"
                            "2026-01-01 12:00:00.000 ERROR broken\n"
                            "[WARNING] caution\n[INFO] error is not a log level here\n"
                            "continuation of stack trace\n")
        result = self.run_cli("log-summary", path, "--fail-on-error", code=1)
        self.assertEqual(result["levels"]["INFO"], 2)
        self.assertEqual(result["levels"]["WARN"], 1)
        self.assertEqual(result["levels"]["ERROR"], 1)
        self.assertEqual(result["levels"]["UNCLASSIFIED"], 1)
        self.assertEqual(self.run_cli("log-summary", path)["lines"], 5)


if __name__ == "__main__":
    unittest.main()
