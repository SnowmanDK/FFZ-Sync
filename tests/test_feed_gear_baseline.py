"""Regression tests for Feed Motor Gear lifetime-based service accounting."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "FFZSync" / "extruders.py"
SPEC = importlib.util.spec_from_file_location("ffz_extruders_test", SOURCE)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
ExtruderRegistry = MODULE.ExtruderRegistry


class FeedGearBaselineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.registry = ExtruderRegistry(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def save(self, component):
        data = {
            "reference": {"time": 100, "approved_at": 100, "total_hours": 276,
                          "source": "manual_printer_counter"},
            "extruders": [component], "assignments": {"S1": component["id"]},
            "assignment_history": [{"slot": "S1", "id": component["id"], "time": 100}],
        }
        self.registry.write({"printer": data})
        return data

    def test_new_component_counts_existing_lifetime_from_first_service(self):
        component = self.registry.component("Extruder A", 69.05, 100)
        gear = component["tasks"]["feed_gear"]
        self.assertEqual(gear["baseline_hours"], 0)
        self.assertEqual(component["hours"] - gear["baseline_hours"], 69.05)
        self.assertEqual(gear["history"], [])

    def test_upgrade_migrates_unserviced_legacy_baseline_once(self):
        component = self.registry.component("Extruder A", 69.05, 100)
        gear = component["tasks"]["feed_gear"]
        gear.pop("baseline_version")
        gear["baseline_hours"] = 68.65
        self.save(component)

        loaded = self.registry.read()["printer"]["extruders"][0]
        self.assertEqual(loaded["tasks"]["feed_gear"]["baseline_hours"], 0)
        self.assertEqual(loaded["tasks"]["feed_gear"]["baseline_version"], 2)

        # A second read must not reset a manually/service-adjusted baseline.
        loaded["tasks"]["feed_gear"]["baseline_hours"] = 10
        self.registry.write({"printer": {"reference": {"time": 100},
                                         "extruders": [loaded],
                                         "assignments": {}, "assignment_history": []}})
        self.assertEqual(self.registry.read()["printer"]["extruders"][0]
                         ["tasks"]["feed_gear"]["baseline_hours"], 10)

    def test_upgrade_preserves_recorded_service_baseline(self):
        component = self.registry.component("Extruder A", 69.05, 100)
        gear = component["tasks"]["feed_gear"]
        gear.pop("baseline_version")
        gear["baseline_hours"] = 40
        gear["history"] = [{"time": 90, "hours": 40}]
        self.save(component)

        loaded = self.registry.read()["printer"]["extruders"][0]["tasks"]["feed_gear"]
        self.assertEqual(loaded["baseline_hours"], 40)
        self.assertEqual(loaded["history"], [{"time": 90, "hours": 40}])
        self.assertEqual(loaded["baseline_version"], 2)

    def test_manual_lifetime_correction_without_service_changes_usage(self):
        component = self.registry.component("Extruder A", 69.05, 100)
        self.save(component)
        component_id = component["id"]
        result = self.registry.update("printer", {
            "action": "edit", "id": component_id, "name": "Extruder A",
            "hours": 70.0, "original_hours": 69.05,
        })
        component = result["extruders"][0]
        gear = component["tasks"]["feed_gear"]
        self.assertEqual(component["hours"] - gear["baseline_hours"], 70.0)

    def test_manual_lifetime_correction_after_service_preserves_since_service_usage(self):
        component = self.registry.component("Extruder A", 69.05, 100)
        gear = component["tasks"]["feed_gear"]
        gear["baseline_hours"] = 60
        gear["history"] = [{"time": 90, "hours": 60}]
        self.save(component)

        result = self.registry.update("printer", {
            "action": "edit", "id": component["id"], "name": "Extruder A",
            "hours": 70.0, "original_hours": 69.05,
        })
        component = result["extruders"][0]
        self.assertEqual(component["tasks"]["feed_gear"]["baseline_hours"], 60.95)
        self.assertAlmostEqual(component["hours"] - component["tasks"]["feed_gear"]["baseline_hours"], 9.05)


    def test_address_change_preserves_uuid_accounting(self):
        from unittest.mock import patch
        import uuid
        pid = str(uuid.uuid4())
        component = self.registry.component("Extruder A", 69.05, 100)
        data = self.save(component)
        self.registry.write({pid: data})
        jobs = [{"job_id": "1", "start_time": 101, "end_time": 200,
                 "status": "completed", "print_duration": 60}]
        with patch.object(MODULE, "history", return_value=jobs) as history:
            self.registry.scan(pid, lambda address, job: {0: (60, 1)}, address="192.0.2.1")
            self.registry.scan(pid, lambda address, job: {0: (60, 1)}, address="192.0.2.2")
            self.assertEqual([call.args[0] for call in history.call_args_list],
                             ["192.0.2.1", "192.0.2.2"])
        records = self.registry.read()
        self.assertEqual(set(records), {pid})
        self.assertAlmostEqual(records[pid]["extruders"][0]["hours"], 69.05 + 60 / 3600)
        self.assertEqual(records[pid]["checkpoint"], [200, "1"])

    def test_prepare_uses_transport_not_uuid(self):
        from unittest.mock import patch
        import uuid
        pid = str(uuid.uuid4())
        with patch.object(MODULE, "moonraker", return_value={"job_totals": {"total_print_time": 3600}}) as api:
            proposal = self.registry.prepare(pid, True, address="192.0.2.1")
        api.assert_called_once_with("192.0.2.1", "/server/history/totals")
        self.assertEqual(proposal["printer"], pid)
        self.assertEqual(proposal["total_hours"], 1)


if __name__ == "__main__":
    unittest.main()
