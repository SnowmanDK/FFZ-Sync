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
