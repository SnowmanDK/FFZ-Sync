
import importlib
from pathlib import Path
import sys
import tempfile
import threading
import types
import unittest
from unittest.mock import patch
import uuid


class MaintenanceCutoverTests(unittest.TestCase):
    def setUp(self):
        orca = types.ModuleType("orca")
        orca.script = types.ModuleType("orca.script")
        orca.pages = types.ModuleType("orca.pages")
        orca.base = orca.script.ScriptPluginCapabilityBase = orca.pages.PagesPluginCapabilityBase = object
        orca.plugin = lambda cls: cls
        self.addCleanup(sys.modules.pop, "FFZSync", None)
        with patch.dict(sys.modules, {"orca": orca, "orca.script": orca.script, "orca.pages": orca.pages}):
            self.plugin = importlib.import_module("FFZSync")
        plugin = self.plugin
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        home = Path(directory.name)
        self.server = types.SimpleNamespace(maintenance_migration_lock=threading.RLock())
        self.evidence = ["cpu:printer-1"]
        self.active_address = "192.0.2.1"
        values = {
            "USER_CONFIG_DIR": str(home),
            "NOZZLE_REGISTRY_PATH": str(home / "nozzles.json"),
            "NOZZLE_PENDING_PATH": str(home / "nozzles.pending"),
            "NOZZLE_BACKUP_PATH": str(home / "nozzles.backup"),
            "_printer_registry": plugin.PrinterRegistry(home),
            "_component_registry": plugin.ComponentRegistry(home),
            "_extruders": plugin.ExtruderRegistry(home),
            "active_printer_connection": lambda: ("Creator", self.active_address),
            "printer_host_declared": lambda _: True,
            "read_hardware_identity": lambda *_: self.evidence,
            "_maintenance_moonraker_request": lambda *_: {
                "system_info": {"cpu_info": {"serial_number": self.evidence[0].split(":")[1]}}
            },
            "debug_event": lambda *args, **kwargs: None,
            "sync_orca_nozzle_diameters_from_registry": lambda _: {"changed": False},
        }
        overrides = patch.multiple(plugin, **values)
        overrides.start()
        self.addCleanup(overrides.stop)

    def test_confirmed_ownership_and_manager_updates_survive_address_change(self):
        plugin = self.plugin
        plugin.write_nozzle_registry({
            "schema_version": 1,
            "nozzles": [{"id": "nozzle", "name": "A", "hours": 42, "diameter": .4}],
            "assignments": {"S1": "nozzle"},
            "assignment_history": [{"nozzle_id": "nozzle", "slot": "S1",
                                    "time": 100, "printer_ip": self.active_address}],
        })
        extruder = plugin._extruders.component("Original", 1200, 100)
        extruder["tasks"]["feed_gear"].update(baseline_hours=1200)
        extruder["tasks"]["feed_gear"].pop("baseline_version")
        plugin._extruders.write({self.active_address: {
            "reference": {"time": 100}, "extruders": [extruder],
            "assignments": {"S1": extruder["id"]},
            "assignment_history": [{"id": extruder["id"], "slot": "S1", "time": 100}],
        }})
        review = plugin._maintenance_migration_request(self.server, {"action": "review"})
        self.assertEqual(plugin._printer_registry.read(), {})
        selected = self.active_address
        migrated = plugin._maintenance_migration_request(self.server, {
            "action": "confirm", "confirmed": True, "token": review["token"], "source": selected,
        })
        pid = migrated["printer_id"]
        self.assertEqual(str(uuid.UUID(pid)), pid)
        self.active_address = "192.0.2.2"
        self.assertEqual(plugin._selected_maintenance_printer(), (self.active_address, pid))
        nozzle = plugin.update_nozzle_registry({
            "action": "record_service", "id": "nozzle", "printer_id": pid,
        })["nozzles"][0]
        self.assertEqual(nozzle["service_baseline_hours"], 42)
        gear = plugin._component_registry.read()["components"][extruder["id"]]["tasks"]["feed_gear"]
        self.assertEqual(gear["baseline_hours"], 0)
        view = plugin._update_global_extruders(self.active_address, pid, {
            "action": "service", "id": extruder["id"], "task": "feed_gear",
        })
        self.assertEqual(view["registry"]["extruders"][0]["tasks"]["feed_gear"]["baseline_hours"], 1200)
        self.assertNotIn("service_baseline_hours", plugin.read_nozzle_registry_raw()["nozzles"][0])
        self.assertEqual(plugin._extruders.read_raw()[selected]["extruders"][0], extruder)

    def test_same_global_extruder_can_be_moved_to_a_second_printer(self):
        plugin = self.plugin
        source = self.active_address
        initial = plugin._extruders.component("Original", 1200, 100)
        plugin._extruders.write({source: {
            "reference": {"time": 100}, "extruders": [initial],
            "assignments": {"S1": initial["id"]},
            "assignment_history": [{"id": initial["id"], "slot": "S1", "time": 100}],
        }})

        def migrate(key):
            review = plugin._maintenance_migration_request(self.server, {"action": "review"})
            return plugin._maintenance_migration_request(self.server, {
                "action": "confirm", "confirmed": True, "token": review["token"], "source": key,
            })["printer_id"]

        first = migrate(source)
        plugin._update_global_extruders(source, first, {
            "action": "service", "id": initial["id"], "task": "feed_gear",
        })
        plugin._update_global_extruders(source, first, {"action": "assign", "slot": "S1", "id": None})
        self.active_address = "192.0.2.2"
        self.evidence = ["cpu:printer-2"]
        second = migrate("")
        prepared = plugin._update_global_extruders(self.active_address, second, {"action": "prepare"})
        plugin._update_global_extruders(self.active_address, second, {
            "action": "initialize", "token": prepared["proposal"]["token"],
            "extruders": [{"name": "Second Printer", "hours": 0}],
        })
        view = plugin._update_global_extruders(self.active_address, second, {
            "action": "assign", "slot": "S1", "id": initial["id"],
        })
        original = next(row for row in view["registry"]["extruders"] if row["id"] == initial["id"])
        self.assertEqual(original["hours"], 1200)
        self.assertEqual(original["tasks"]["feed_gear"]["history"][0]["hours"], 1200)
        self.assertEqual(view["registry"]["assignments"]["S1"], initial["id"])
        self.assertEqual(plugin._component_registry.read()["assignments"][first], {})

    def test_migration_rejects_changed_hardware_before_import(self):
        plugin = self.plugin
        review = plugin._maintenance_migration_request(self.server, {"action": "review"})
        self.evidence = ["cpu:printer-2"]
        with self.assertRaisesRegex(ValueError, "changed"):
            plugin._maintenance_migration_request(self.server, {
                "action": "confirm", "confirmed": True, "token": review["token"], "source": "",
            })
        self.assertEqual(plugin._printer_registry.read(), {})

