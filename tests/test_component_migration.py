import importlib.util
from pathlib import Path
import unittest
import uuid
import copy

def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parents[1] / "FFZSync" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

migration = load("component_migration")
components = load("components")


class ComponentMigrationTests(unittest.TestCase):
    def setUp(self):
        self.pid = str(uuid.uuid4())
        self.nozzles = {"nozzles": [{"id": "n1", "name": "A", "hours": 42,
                                    "diameter": .25, "service_history": [{"hours": 20}]}],
                        "assignments": {"S1": "n1"},
                        "assignment_history": [{"slot": "S1", "nozzle_id": "n1", "time": 10}]}
        self.extruders = {"extruders": [{"id": "e1", "name": "B", "hours": 1234,
                                        "tasks": {"feed_gear": {"history": [{"hours": 1000}]}}}],
                          "assignments": {"S1": "e1"},
                          "assignment_history": [{"slot": "S1", "id": "e1", "time": 5}]}

    def migrate(self, data=None, confirmed=True, pid=None):
        return migration.import_legacy_components(
            components.empty_registry() if data is None else data,
            pid or self.pid, self.nozzles, self.extruders, confirmed=confirmed)

    def test_preserves_records_and_history(self):
        before = copy.deepcopy((self.nozzles, self.extruders))
        result = self.migrate()
        self.assertEqual((self.nozzles, self.extruders), before)
        for source, cid in ((self.nozzles["nozzles"][0], "n1"), (self.extruders["extruders"][0], "e1")):
            for key, value in source.items():
                self.assertEqual(result["components"][cid][key], value)
        self.assertEqual(components.component_at(result, self.pid, "S1", "nozzle", 11), "n1")
        self.assertEqual(components.component_at(result, self.pid, "S1", "extruder", 6), "e1")
        self.assertIsNone(components.component_at(result, self.pid, "S1", "nozzle", 9))

    def test_requires_confirmation_and_uuid(self):
        with self.assertRaises(ValueError):
            self.migrate(confirmed=False)
        with self.assertRaises(ValueError):
            self.migrate(pid="192.168.1.10")

    def test_rejects_repeat_and_collision(self):
        result = self.migrate()
        with self.assertRaises(ValueError):
            self.migrate(result)
        with self.assertRaises(ValueError):
            self.migrate(result, pid=str(uuid.uuid4()))

    def test_rejects_inconsistent_history(self):
        self.nozzles["assignment_history"] = []
        with self.assertRaises(ValueError):
            self.migrate()


    def test_accounting_snapshots_preserved(self):
        self.nozzles["history_checkpoints"] = {"legacy": {"job_id": "0000A4"}}
        self.nozzles["usage_jobs"] = [{"job_key": "legacy:0000A4"}]
        self.extruders["checkpoint"] = [42, "0000A4"]
        self.extruders["reference"] = {"time": 5, "total_hours": 1234}
        self.extruders["activity"] = {"hours_per_day": 6}
        result = self.migrate()
        accounting = result["legacy_accounting"][self.pid]
        for kind, source in (("nozzles", self.nozzles), ("extruders", self.extruders)):
            for key, value in accounting[kind].items():
                self.assertEqual(value, source[key])
        self.assertEqual(accounting["extruders"]["checkpoint"], [42, "0000A4"])
        self.extruders["checkpoint"][0] = 99
        self.assertEqual(accounting["extruders"]["checkpoint"], [42, "0000A4"])

    def test_journaled_import(self):
        import tempfile
        identity = load("printer_identity")
        with tempfile.TemporaryDirectory() as directory:
            printers = identity.PrinterRegistry(directory)
            pid = printers.resolve(["cpu:test"], register=True)["printer_id"]
            registry = components.ComponentRegistry(directory)
            journal = identity.MigrationJournal(directory)
            coordinator = identity.MigrationCoordinator(
                journal, [printers.lock, registry.lock],
                {"printer_registry": printers.read, "components": registry.read},
                {"printer_registry": printers._write, "components": registry.write})
            self.assertEqual(migration.prepare_component_import(
                coordinator, pid, "legacy", self.nozzles, self.extruders),
                "confirmation_required")
            self.assertEqual(registry.read(), components.empty_registry())
            self.assertEqual(migration.prepare_component_import(
                coordinator, pid, "legacy", self.nozzles, self.extruders,
                confirmed=True), "completed")
            self.assertEqual(registry.read()["components"]["n1"]["hours"], 42)
            self.assertIsNone(journal.read())
            self.assertEqual(migration.prepare_component_import(
                coordinator, pid, "legacy", self.nozzles, self.extruders,
                confirmed=True), "already_migrated")


    def test_historical_job_after_transfer(self):
        data = self.migrate()
        other = str(uuid.uuid4())
        data = components.unmount_component(data, self.pid, "S1", "nozzle", 4000)
        data = components.assign_component(data, "n1", other, "S2", "nozzle", 4001)
        updated = components.record_component_job(data, self.pid, "nozzle", "job1", 10, 3610, {"S1": 1})
        self.assertEqual(updated["components"]["n1"]["hours"], 43)
        self.assertEqual(data["components"]["n1"]["hours"], 42)
        self.assertEqual(components.record_component_job(updated, self.pid, "nozzle", "job1", 10, 3610, {"S1": 1}), updated)
        with self.assertRaises(ValueError):
            components.record_component_job(updated, self.pid, "nozzle", "job1", 10, 3610, {"S1": .5})
        with self.assertRaises(ValueError):
            components.record_component_job(updated, self.pid, "nozzle", "job2", 3900, 4100, {"S1": .01})

    def test_delayed_extruder_accounting_preserves_service_baseline(self):
        self.extruders["extruders"][0]["tasks"]["feed_gear"].update(
            baseline_time=4000, baseline_hours=1000)
        data = self.migrate()
        updated = components.record_component_job(data, self.pid, "extruder", "job1", 5, 3605, {"S1": 1})
        gear = updated["components"]["e1"]["tasks"]["feed_gear"]
        self.assertEqual(gear["baseline_hours"], 1001)
        self.assertEqual(updated["components"]["e1"]["hours"], 1235)


    def test_interrupted_import_recovers_without_duplicate_components(self):
        import tempfile
        identity = load("printer_identity")
        with tempfile.TemporaryDirectory() as directory:
            printers = identity.PrinterRegistry(directory)
            pid = printers.resolve(["cpu:test"], register=True)["printer_id"]
            registry = components.ComponentRegistry(directory)
            journal = identity.MigrationJournal(directory)
            def interrupted_write(records):
                raise OSError("simulated interruption before ownership marker")
            readers = {"printer_registry": printers.read, "components": registry.read}
            writers = {"printer_registry": interrupted_write, "components": registry.write}
            coordinator = identity.MigrationCoordinator(
                journal, [printers.lock, registry.lock], readers, writers)
            with self.assertRaises(OSError):
                migration.prepare_component_import(
                    coordinator, pid, "legacy", self.nozzles, self.extruders, confirmed=True)
            self.assertIsNotNone(journal.read())
            imported = registry.read()
            self.assertEqual(len(imported["components"]), 2)
            writers["printer_registry"] = printers._write
            self.assertEqual(coordinator.recover(), "completed")
            self.assertEqual(registry.read(), imported)
            self.assertIsNone(journal.read())
            self.assertEqual(coordinator.recover(), "no_pending_migration")

    def test_mixed_legacy_ownership_refused(self):
        import tempfile
        identity = load("printer_identity")
        with tempfile.TemporaryDirectory() as directory:
            printers = identity.PrinterRegistry(directory)
            pid = printers.resolve(["cpu:test"], register=True)["printer_id"]
            registry = components.ComponentRegistry(directory)
            self.nozzles["assignment_history"][0]["printer_ip"] = "other"
            coordinator = identity.MigrationCoordinator(
                identity.MigrationJournal(directory), [printers.lock, registry.lock],
                {"printer_registry": printers.read, "components": registry.read,
                 "nozzles": lambda: self.nozzles, "extruders": lambda: {"legacy": self.extruders}},
                {"printer_registry": printers._write, "components": registry.write})
            with self.assertRaises(ValueError):
                migration.import_from_readers(coordinator, pid, "legacy", confirmed=True)
            self.assertEqual(registry.read(), components.empty_registry())
            self.assertIsNone(coordinator.journal.read())


    def test_detached_component_views_preserve_history(self):
        data = self.migrate()
        before = copy.deepcopy(data)
        for kind, view, cid in (
            ("nozzles", migration.legacy_nozzle_view, "n1"),
            ("extruders", migration.legacy_extruder_view, "e1"),
        ):
            projected = view(data, self.pid)
            self.assertEqual(projected["assignments"], {"S1": cid})
            self.assertEqual(projected[kind][0]["hours"], data["components"][cid]["hours"])
            self.assertEqual(len(projected["assignment_history"]), 1)
            projected[kind][0]["hours"] = 0
            projected["assignments"].clear()
            projected["assignment_history"].clear()
            self.assertIsNone(view(data, str(uuid.uuid4())))
        self.assertEqual(data, before)

    def test_views_follow_transferred_component(self):
        data = self.migrate()
        other = str(uuid.uuid4())
        data["legacy_accounting"][other] = {"nozzles": {}, "extruders": {}}
        data = components.unmount_component(data, self.pid, "S1", "extruder", 20)
        data = components.assign_component(data, "e1", other, "S2", "extruder", 21)
        old = migration.legacy_extruder_view(data, self.pid)
        new = migration.legacy_extruder_view(data, other)
        self.assertEqual(old["assignments"], {})
        self.assertEqual(new["assignments"], {"S2": "e1"})
        self.assertEqual(old["extruders"][0]["id"], new["extruders"][0]["id"])
        self.assertEqual(new["extruders"][0]["hours"], 1234)


    def test_imported_extruder_checkpoint_prevents_replay(self):
        self.extruders["checkpoint"] = [3605, "job1"]
        data = self.migrate()
        self.assertEqual(components.record_component_job(
            data, self.pid, "extruder", "job1", 5, 3605, {"S1": 1}), data)
        updated = components.record_component_job(
            data, self.pid, "extruder", "job2", 3605, 7205, {"S1": 1})
        self.assertEqual(updated["components"]["e1"]["hours"], 1235)
        self.assertEqual(components.record_component_job(
            updated, self.pid, "extruder", "job2", 3605, 7205, {"S1": 1}), updated)


    def test_nozzle_accounting_normalization_and_replay(self):
        self.nozzles["history_checkpoints"] = {"legacy": {
            "last_processed_end_time": 3610, "last_processed_job_id": "job1"}}
        self.nozzles["usage_jobs"] = [{"job_key": "legacy:job3", "estimated_hours": 1}]
        normalized = migration.normalize_nozzle_accounting(self.nozzles, "legacy", self.pid)
        self.assertIn("legacy", self.nozzles["history_checkpoints"])
        self.assertEqual(normalized["usage_jobs"][0]["job_key"], self.pid + ":job3")
        data = migration.import_legacy_components(components.empty_registry(), self.pid,
            normalized, self.extruders, confirmed=True)
        for job, start, end in (("job1", 10, 3610), ("job3", 7210, 10810)):
            self.assertEqual(components.record_component_job(
                data, self.pid, "nozzle", job, start, end, {"S1": 1}), data)
        updated = components.record_component_job(
            data, self.pid, "nozzle", "job2", 3610, 7210, {"S1": 1})
        self.assertEqual(updated["components"]["n1"]["hours"], 43)
        self.nozzles["usage_jobs"].append({"job_key": "other:job4"})
        with self.assertRaises(ValueError):
            migration.normalize_nozzle_accounting(self.nozzles, "legacy", self.pid)


    def test_maintenance_gate_requires_hardware_and_migration(self):
        import tempfile
        identity = load("printer_identity")
        with tempfile.TemporaryDirectory() as directory:
            printers = identity.PrinterRegistry(directory)
            registry = components.ComponentRegistry(directory)
            journal = identity.MigrationJournal(directory)
            def request(address, endpoint):
                self.assertEqual(endpoint, "/machine/system_info")
                return {"system_info": {"cpu_info": {"serial_number": "test"}}}
            def gate(address):
                return identity.maintenance_identity(printers, address, request, registry, journal)
            self.assertEqual(gate("192.0.2.1")["status"], "unregistered")
            pid = printers.resolve(["cpu:test"], register=True)["printer_id"]
            self.assertEqual(gate("192.0.2.1")["status"], "migration_required")
            registry.write(self.migrate(pid=pid))
            for address in ("192.0.2.1", "192.0.2.2"):
                self.assertEqual(gate(address), {"status": "ready", "printer_id": pid})
            self.assertEqual(identity.maintenance_identity(
                printers, "192.0.2.1", lambda *_: {"system_info": {}},
                registry, journal)["status"], "manual_required")


    def test_atomic_print_accounting_and_retry(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            registry = components.ComponentRegistry(directory)
            registry.write(self.migrate())
            result = components.account_print_job(registry, self.pid, "new", 10, 3610, {0: 3600})
            self.assertEqual(result["components"]["n1"]["hours"], 43)
            self.assertEqual(result["components"]["e1"]["hours"], 1235)
            self.assertEqual(components.account_print_job(
                registry, self.pid, "new", 10, 3610, {0: 3600}), result)
            with self.assertRaises(ValueError):
                components.account_print_job(registry, self.pid, "invalid", 3610, 7210, {0: 3601})
            self.assertEqual(registry.read(), result)

    def test_atomic_print_accounting_rolls_back_both_kinds(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            registry = components.ComponentRegistry(directory)
            data = self.migrate()
            data = components.unmount_component(data, self.pid, "S1", "extruder", 20)
            registry.write(data)
            with self.assertRaises(ValueError):
                components.account_print_job(registry, self.pid, "new", 20, 3620, {0: 3600})
            self.assertEqual(registry.read(), data)


    def test_global_history_scan_revalidates_identity_and_deduplicates(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            registry = components.ComponentRegistry(directory)
            registry.write(self.migrate())
            job = dict(job_id="new", start_time=10, end_time=3610, status="completed")
            checks = iter((True, False))
            before = registry.read()
            with self.assertRaisesRegex(ValueError, "identity changed"):
                components.scan_global_history(registry, self.pid, [job],
                    lambda _: {0: 3600}, lambda: next(checks))
            self.assertEqual(registry.read(), before)
            self.assertEqual(components.scan_global_history(registry, self.pid, [job],
                lambda _: {0: 3600}, lambda: True), 1)
            self.assertEqual(components.scan_global_history(registry, self.pid, [job],
                lambda _: self.fail("Already accounted"), lambda: True), 0)
            self.assertEqual(registry.read()["components"]["n1"]["hours"], 43)


    def test_interrupted_global_history_requires_progress(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            registry = components.ComponentRegistry(directory)
            registry.write(self.migrate())
            job = dict(job_id="partial", start_time=10, end_time=3610, status="cancelled")
            before = registry.read()
            for estimate in (None, {}):
                self.assertEqual(components.scan_global_history(registry, self.pid, [job],
                    lambda _: estimate, lambda: True), 0)
                self.assertEqual(registry.read()["components"], before["components"])
                self.assertIn("partial", registry.read()["unresolved_jobs"][self.pid])
            self.assertEqual(components.scan_global_history(registry, self.pid, [job],
                lambda _: {0: 1800}, lambda: True), 1)
            self.assertEqual(registry.read()["components"]["n1"]["hours"], 42.5)
            self.assertNotIn("partial", registry.read()["unresolved_jobs"][self.pid])
            self.assertEqual(components.scan_global_history(registry, self.pid, [job],
                lambda _: self.fail("Duplicate interrupted job"), lambda: True), 0)


    def test_unresolved_job_retried_outside_history_window(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            registry = components.ComponentRegistry(directory)
            registry.write(self.migrate())
            job = dict(job_id="partial", filename="tower.gcode",
                       start_time=10, end_time=3610, status="cancelled")
            later = dict(job_id="later", filename="next.gcode",
                         start_time=3611, end_time=7211, status="completed")
            self.assertEqual(components.scan_global_history(registry, self.pid,
                [job, later], lambda j: None if j["job_id"] == "partial" else {0: 3600},
                lambda: True), 1)
            self.assertEqual(registry.read()["components"]["n1"]["hours"], 43)
            self.assertEqual(components.scan_global_history(registry, self.pid,
                [], lambda j: {0: 1800} if j["filename"] == "tower.gcode" else None,
                lambda: True), 1)
            self.assertEqual(registry.read()["components"]["n1"]["hours"], 43.5)
            self.assertFalse(registry.read()["unresolved_jobs"][self.pid])
