import ast
import importlib.util
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

PACKAGE = Path(__file__).resolve().parents[1] / "FFZSync"
SPEC = importlib.util.spec_from_file_location("extruders", PACKAGE / "extruders.py")
extruders = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(extruders)


class ExtruderTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.registry = extruders.ExtruderRegistry(directory.name)
        self.printer = "printer"
        self.now = 10_000_000
        clock = patch.object(extruders.time, "time", side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def initialize(self, total=1200, hours=None):
        with patch.object(extruders, "moonraker",
                          return_value={"job_totals": {"total_print_time": total * 3600}}):
            proposal = self.registry.prepare(self.printer, total > 0)
        starting = [total / 4] * 4 if hours is None else hours
        result = self.action("initialize", token=proposal["token"],
            total_hours=274.95 if total > 0 else None, extruders=[
                {"name": "Extruder " + name, "hours": value}
                for name, value in zip("ABCD", starting)])
        return proposal, result

    def action(self, action, **fields):
        return self.registry.update(self.printer, {"action": action, **fields})

    def job(self, identifier, start, end, status="completed", duration=3600):
        return {"job_id": identifier, "start_time": start, "end_time": end,
                "status": status, "print_duration": duration}

    def scan(self, jobs, estimate=None):
        with patch.object(extruders, "history", return_value=jobs):
            with patch.object(self, "estimate", return_value=estimate, create=True) as analyze:
                self.registry.scan(self.printer, analyze)
                return analyze

    def test_initialization_and_restart_preserve_nozzle_data(self):
        nozzle = self.directory / "nozzle_registry.json"
        nozzle.write_text(json.dumps({"nozzles": [{"id": "test", "hours": 900}]}))
        original = nozzle.read_bytes()
        proposal, data = self.initialize(hours=[300, 290.5, 310, 300])
        self.assertEqual(proposal["total_hours"], 1200)
        self.assertEqual(data["reference"]["time"], self.now)
        self.assertEqual(data["reference"]["total_hours"], 274.95)
        self.assertEqual(data["reference"]["source"], "manual_printer_counter")
        self.assertEqual(data["extruders"][1]["hours"], 290.5)
        self.registry = extruders.ExtruderRegistry(self.directory)
        self.assertEqual(self.registry.view(self.printer)["registry"], data)
        with self.assertRaisesRegex(ValueError, "already"):
            self.registry.prepare(self.printer, True)
        with self.assertRaisesRegex(ValueError, "already"):
            self.action("initialize")
        result = self.action("add", name="Spare")
        self.assertEqual(result["extruders"][-1]["hours"], 0)
        self.assertEqual(nozzle.read_bytes(), original)

    def test_comma_and_period_for_extruder_hours_and_intervals(self):
        self.assertEqual(extruders.decimal_number("274,95"), 274.95)
        self.assertEqual(extruders.decimal_number("274.95"), 274.95)
        with self.assertRaises(ValueError):
            extruders.decimal_number("274,9.5")

    def test_manual_initialization(self):
        proposal, data = self.initialize(total=0, hours=[12])
        self.assertIsNone(proposal["total_hours"])
        self.assertIsNone(data["reference"]["total_hours"])
        self.assertEqual(data["reference"]["source"], "moonraker_history")
        self.assertEqual(data["extruders"][0]["hours"], 12)
        self.assertEqual(len(data["assignments"]), 1)

    def test_old_active_and_duplicate_jobs(self):
        _, data = self.initialize()
        jobs = [self.job("old", self.now - 100, self.now - 10),
                self.job("overlap", self.now - 1, self.now + 900),
                self.job("new", self.now + 1000, self.now + 5000, "cancelled")]
        self.now += 5001
        analysis = self.scan(jobs, {0: (1800, 25), 1: (900, 12)})
        analysis.assert_called_once_with(self.printer, jobs[-1])
        self.registry = extruders.ExtruderRegistry(self.directory)
        self.scan(jobs, {0: (1800, 25)}).assert_not_called()
        result = self.registry.view(self.printer)["registry"]
        self.assertEqual([x["hours"] for x in result["extruders"]], [300.5, 300.25, 300, 300])
        self.assertEqual(result["reference"], data["reference"])

    def test_historical_assignment_follows_moved_component(self):
        _, data = self.initialize()
        item = data["extruders"][0]
        start = self.now + 10
        end = start + 3600
        self.now = end + 10
        self.action("assign", slot="S4", id=item["id"])
        during_end = self.now + 1000
        jobs = [self.job("first", start, end),
                self.job("second", self.now + 1, during_end)]
        self.now = during_end + 1
        with patch.object(extruders, "history", return_value=jobs):
            self.registry.scan(self.printer, lambda _, job: {
                0 if job["job_id"] == "first" else 3: (900, 10)})
        result = self.registry.view(self.printer)["registry"]
        self.assertIsNone(result["assignments"]["S1"])
        self.assertEqual(result["assignments"]["S4"], item["id"])
        self.assertEqual(result["extruders"][0]["hours"], 300.5)

    def test_independent_tasks_and_manual_correction(self):
        _, data = self.initialize()
        item_id = data["extruders"][0]["id"]
        self.now += 86400
        self.action("interval", id=item_id, task="feed_gear", interval=0)
        self.action("interval", id=item_id, task="cooling_fan", interval=6)
        result = self.action("service", id=item_id, task="cooling_fan")
        item = result["extruders"][0]
        self.assertEqual(item["hours"], 300)
        self.assertEqual(item["tasks"]["cooling_fan"]["history"], [{"time": self.now, "hours": 300}])
        self.assertEqual(item["tasks"]["feed_gear"]["interval"], 0)
        self.assertEqual(item["tasks"]["heatsink_fan"], data["extruders"][0]["tasks"]["heatsink_fan"])
        self.action("interval", id=item_id, task="cooling_fan", interval=None)
        result = self.action("edit", id=item_id, name="Original", hours=500, original_hours=300)
        item = result["extruders"][0]
        self.assertEqual(item["hours"], 500)
        self.assertEqual(item["tasks"]["feed_gear"]["baseline_hours"], 0)
        self.assertEqual(item["tasks"]["cooling_fan"]["baseline_time"], self.now)
        self.assertIsNone(item["tasks"]["cooling_fan"]["interval"])

    def test_job_recorded_late_does_not_add_time_since_service(self):
        _, data = self.initialize()
        job = self.job("recent", self.now + 10, self.now + 4000)
        self.now += 4010
        self.action("service", id=data["extruders"][0]["id"], task="feed_gear")
        self.scan([job], {0: (1800, 25)})
        item = self.registry.view(self.printer)["registry"]["extruders"][0]
        self.assertEqual(item["hours"], 300.5)
        self.assertEqual(item["tasks"]["feed_gear"]["baseline_hours"], 300.5)

    def test_auto_intervals_include_idle_days_and_paginate(self):
        today = extruders.datetime.date.fromtimestamp(self.now)
        first_day = today - extruders.datetime.timedelta(days=30)
        days = [extruders.datetime.datetime.combine(
            first_day + extruders.datetime.timedelta(days=i), extruders.datetime.time.min
        ).timestamp() for i in range(30)]
        boundary = days[0]
        prior = self.job("prior", boundary - 3600, boundary, duration=3600)
        for hours_per_day, expected in [(0, 9), (4.99, 9), (5, 6), (9.99, 6), (10, 3)]:
            duration = hours_per_day * 3600
            jobs = [self.job(str(i), midnight + 1, midnight + 1 + duration, duration=duration)
                    for i, midnight in enumerate(days)] if hours_per_day else []

            def moonraker(_printer, _path, **params):
                if params["limit"] == 1:
                    return {"jobs": [prior]}
                offset = params["start"]
                return {"jobs": jobs[offset:offset + params["limit"]]}

            with patch.object(extruders, "moonraker", side_effect=moonraker):
                result = extruders.recent_print_usage(self.printer, self.now)
            self.assertEqual(result["months"], expected)
            self.assertTrue(math.isclose(result["hours_per_day"], hours_per_day))

    def test_insufficient_history(self):
        self.initialize()
        with patch.object(extruders, "moonraker", return_value={"jobs": []}):
            self.registry.refresh_activity(self.printer)
        result = self.registry.view(self.printer)["activity"]
        self.assertIn("30 days", result["error"])
        self.assertNotIn("months", result)

    def test_daily_activity_persistence_and_failure(self):
        self.initialize()
        with patch.object(extruders, "recent_print_usage", return_value={"hours_per_day": 6, "months": 6}) as calculate:
            self.registry.refresh_activity(self.printer)
            self.registry.refresh_activity(self.printer)
            calculate.assert_called_once()
        saved = self.registry.view(self.printer)["activity"]
        self.registry = extruders.ExtruderRegistry(self.directory)
        self.assertEqual(self.registry.view(self.printer)["activity"], saved)
        self.now += 86400
        with patch.object(extruders, "recent_print_usage", side_effect=OSError("offline")):
            self.registry.refresh_activity(self.printer)
        self.assertEqual(self.registry.view(self.printer)["activity"]["months"], 6)
        self.assertEqual(self.registry.view(self.printer)["activity"]["calculated_at"], saved["calculated_at"])
        self.assertEqual(extruders.ExtruderRegistry(self.directory).view(self.printer)["activity"], saved)

    def test_interrupted_job_uses_shared_gcode_prefix(self):
        import re
        import urllib.request
        from io import BytesIO

        raw = b"T0\nG1 X10 E1 F600\nT1\nG1 X20 E1 F600\n"
        observation = {"file_position": raw.index(b"T1"), "file_size": len(raw)}
        namespace = {"math": math, "re": re, "urllib": urllib, "_GCODE_PARAMS": re.compile(
            r"([XYZEFIJRP])\s*(-?(?:\d+(?:\.\d*)?|\.\d+))", re.I),
            "interrupted_checkpoint": lambda *_: observation}
        functions = {"_estimate_history_job", "estimate_gcode_prefix", "estimate_multitool_extrusion"}
        source = PACKAGE / "__init__.py"
        tree = ast.parse(source.read_text())
        tree.body = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in functions]
        exec(compile(tree, str(source), "exec"), namespace)
        job = self.job("partial", self.now + 1, self.now + 200, "cancelled", 120)
        job.update(filename="test.gcode", filament_used=1)
        with patch.object(urllib.request, "urlopen", side_effect=lambda *_args, **_kw: BytesIO(raw)):
            self.assertEqual(namespace["_estimate_history_job"](self.printer, job), {0: (1.0, 1)})


if __name__ == "__main__":
    unittest.main()
