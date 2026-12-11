import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("components", Path(__file__).resolve().parents[1] / "FFZSync" / "components.py")
components = importlib.util.module_from_spec(spec)
spec.loader.exec_module(components)


class ComponentTests(unittest.TestCase):
    def test_transfer_preserves_lifetime_and_service_history(self):
        data, cid = components.add_component(components.empty_registry(), "extruder", "A", 1234)
        data["components"][cid]["tasks"] = {"feed_gear": {"history": [{"hours": 1000}]}}
        mounted = components.assign_component(data, cid, "printer-a", "S1", "extruder", 10)
        with self.assertRaises(ValueError):
            components.assign_component(mounted, cid, "printer-b", "S2", "extruder", 11)
        stock = components.unmount_component(mounted, "printer-a", "S1", "extruder", 12)
        moved = components.assign_component(stock, cid, "printer-b", "S2", "extruder", 13)
        self.assertEqual(moved["components"][cid]["hours"], 1234)
        self.assertEqual(moved["components"][cid]["tasks"], data["components"][cid]["tasks"])
        self.assertEqual(moved["assignments"]["printer-a"], {})
        self.assertEqual(moved["assignments"]["printer-b"]["extruder:S2"], cid)
        self.assertEqual(len(moved["assignment_history"]), 3)
        self.assertEqual(data["components"][cid]["status"], "in_stock")

    def test_occupied_position_and_wrong_kind_rejected(self):
        data, a = components.add_component(components.empty_registry(), "nozzle", "A")
        data, b = components.add_component(data, "nozzle", "B")
        data = components.assign_component(data, a, "printer-a", "S1", "nozzle", 10)
        with self.assertRaises(ValueError):
            components.assign_component(data, b, "printer-a", "S1", "nozzle", 11)
        with self.assertRaises(ValueError):
            components.assign_component(data, b, "printer-a", "S2", "extruder", 11)
        with self.assertRaises(ValueError):
            components.unmount_component(data, "printer-a", "S1", "nozzle", 9)


    def test_persistent_history_and_stock_status(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            registry = components.ComponentRegistry(directory)
            data, cid = components.add_component(registry.read(), "nozzle", "A", 50)
            registry.write(data)
            registry.update(lambda d: components.assign_component(d, cid, "a", "S1", "nozzle", 10))
            with self.assertRaises(ValueError):
                registry.update(lambda d: components.set_stock_status(d, cid, "defective"))
            registry.update(lambda d: components.unmount_component(d, "a", "S1", "nozzle", 20))
            registry.update(lambda d: components.set_stock_status(d, cid, "transfer"))
            with self.assertRaises(ValueError):
                registry.update(lambda d: components.assign_component(d, cid, "b", "S2", "nozzle", 21))
            registry.update(lambda d: components.set_stock_status(d, cid, "in_stock"))
            registry.update(lambda d: components.assign_component(d, cid, "b", "S2", "nozzle", 30))
            restored = components.ComponentRegistry(directory).read()
            self.assertEqual(components.component_at(restored, "a", "S1", "nozzle", 15), cid)
            self.assertIsNone(components.component_at(restored, "a", "S1", "nozzle", 25))
            self.assertEqual(components.component_at(restored, "b", "S2", "nozzle", 35), cid)
            self.assertEqual(restored["components"][cid]["hours"], 50)

    def test_corrupt_registry_not_overwritten(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            registry = components.ComponentRegistry(directory)
            path = Path(registry.path)
            path.write_text("invalid json", encoding="utf-8")
            with self.assertRaises(ValueError):
                registry.write(components.empty_registry())
            self.assertEqual(path.read_text(encoding="utf-8"), "invalid json")
