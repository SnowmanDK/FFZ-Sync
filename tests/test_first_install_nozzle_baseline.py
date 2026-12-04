"""Regression coverage for first-install nozzle-history baseline (diag.18).

Keep this module independent of Orca's runtime imports: extract the production
pure function from its AST, just as existing test_diag16 does for G-code helpers.
"""
import ast
import math
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "FFZSync" / "__init__.py"
FUNCTIONS = {"_history_checkpoint", "_initial_nozzle_history_checkpoint",
             "_checkpoint_after"}
tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
tree.body = [node for node in tree.body
             if isinstance(node, ast.FunctionDef) and node.name in FUNCTIONS]
scope = {"math": math}
exec(compile(tree, str(SOURCE), "exec"), scope)
baseline = scope["_initial_nozzle_history_checkpoint"]
after = scope["_checkpoint_after"]


def job(identifier, start, end):
    return {"job_id": identifier, "start_time": start, "end_time": end}


def registry(first_assignment=100, **extra):
    result = {"assignment_history": [
        {"printer_ip": "printer", "slot": "S1", "nozzle_id": "physical",
         "time": first_assignment}], "usage_jobs": [], "history_checkpoints": {}}
    result.update(extra)
    return result


class FirstInstallNozzleBaselineTests(unittest.TestCase):
    def test_existing_printer_old_jobs_are_skipped_not_new_jobs(self):
        records = [job("old1", 10, 20), job("old2", 30, 40),
                   job("new", 110, 150)]
        cp = baseline(registry(), "printer", records)
        self.assertEqual(cp, {"last_processed_end_time": 40,
                              "last_processed_job_id": "old2"})
        self.assertFalse(after(records[0], cp))
        self.assertFalse(after(records[1], cp))
        self.assertTrue(after(records[2], cp))

    def test_job_overlapping_first_assignment_is_not_skipped(self):
        records = [job("old", 10, 20), job("overlap", 90, 110),
                   job("new", 120, 130)]
        cp = baseline(registry(), "printer", records)
        self.assertEqual(cp["last_processed_job_id"], "old")
        self.assertTrue(after(records[1], cp))
        self.assertTrue(after(records[2], cp))

    def test_no_old_jobs_no_baseline(self):
        self.assertIsNone(baseline(registry(), "printer",
                                   [job("new", 101, 125)]))
        self.assertIsNone(baseline(registry(), "printer", []))

    def test_existing_checkpoint_is_preserved(self):
        current = {"last_processed_end_time": 50,
                   "last_processed_job_id": "existing"}
        data = registry(history_checkpoints={"printer": current})
        self.assertIsNone(baseline(data, "printer", [job("old", 10, 20)]))
        self.assertEqual(data["history_checkpoints"]["printer"], current)

    def test_legacy_recorded_jobs_are_not_overwritten(self):
        data = registry(usage_jobs=[
            {"job_key": "printer:credited", "end_time": 25}])
        self.assertIsNone(baseline(data, "printer", [job("old", 10, 20)]))

    def test_printer_scope_and_malformed_assignment_times(self):
        data = {"assignment_history": [
            {"printer_ip": "other", "time": 5},
            {"printer_ip": "printer", "time": float("nan")},
            {"printer_ip": "printer", "time": "100"},
            {"printer_ip": "printer", "time": 100},
        ], "usage_jobs": [], "history_checkpoints": {}}
        cp = baseline(data, "printer", [job("old", 10, 20)])
        self.assertEqual(cp["last_processed_job_id"], "old")
        self.assertIsNone(baseline(data, "missing", [job("old", 10, 20)]))

    def test_boundary_timestamp_not_skipped(self):
        # The evidence only justifies skipping jobs ending strictly earlier.
        self.assertIsNone(baseline(registry(), "printer", [job("boundary", 90, 100)]))

    def test_deterministic_job_id_tiebreak(self):
        records = [job("A", 10, 20), job("B", 10, 20)]
        cp = baseline(registry(), "printer", records)
        self.assertEqual(cp["last_processed_job_id"], "B")
        self.assertFalse(after(records[0], cp))


if __name__ == "__main__":
    unittest.main()
