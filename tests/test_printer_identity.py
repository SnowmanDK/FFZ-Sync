import importlib.util
from pathlib import Path
import unittest
import tempfile

spec = importlib.util.spec_from_file_location("printer_identity", Path(__file__).resolve().parents[1] / "FFZSync" / "printer_identity.py")
identity = importlib.util.module_from_spec(spec)
spec.loader.exec_module(identity)


class PrinterIdentityTests(unittest.TestCase):
    def test_extract(self):
        info = {"network": {"wlan0": {"mac_address": "CC:C4:B2:00:00:01"},
                            "eth0": {"mac_address": "02:00:00:00:00:01"}},
                "sd_info": {"serial_number": "1234abcd"},
                "cpu_info": {"serial_number": ""}}
        self.assertEqual(identity.hardware_evidence(info),
                         ["mac:cc:c4:b2:00:00:01", "storage:1234abcd"])

    def test_identical_models_separate(self):
        a = identity.new_printer_record(["mac:00:11:22:33:44:55"])
        b = identity.new_printer_record(["mac:00:11:22:33:44:56"])
        registry = {a["id"]: a, b["id"]: b}
        self.assertNotEqual(a["id"], b["id"])
        for record in (a, b):
            self.assertEqual(identity.match_printer(registry, record["hardware_evidence"]),
                             {"status": "matched", "printer_id": record["id"]})

    def test_conflict(self):
        registry = {"a": {"hardware_evidence": ["mac:a"]},
                    "b": {"hardware_evidence": ["storage:b"]}}
        self.assertEqual(identity.match_printer(registry, ["mac:a", "storage:b"])["status"], "conflict")

    def test_changed_mac(self):
        registry = {"a": {"hardware_evidence": ["mac:a", "storage:b"]}}
        self.assertEqual(identity.match_printer(registry, ["mac:c", "storage:b"])["status"],
                         "confirmation_required")

    def test_no_evidence(self):
        self.assertEqual(identity.match_printer({}, [])["status"], "manual_required")

    def test_unknown_printer(self):
        self.assertEqual(identity.match_printer({}, ["mac:a"])["status"], "unregistered")

    def test_multiple_orca_profiles_and_changed_address(self):
        evidence = identity.hardware_evidence({"network": {"wlan0": {"mac_address": "00:11:22:33:44:55"}}})
        record = identity.new_printer_record(evidence)
        registry = {record["id"]: record}
        for profile, address in (("C5 0.25", "192.168.1.8"), ("C5 0.40", "192.168.1.8"),
                                 ("C5 Mixed", "192.168.1.99")):
            info = {"network": {"wlan0": {"mac_address": "00:11:22:33:44:55",
                                         "ip_addresses": [{"address": address}]}},
                    "profile": profile}
            self.assertEqual(identity.match_printer(registry, identity.hardware_evidence(info)),
                             {"status": "matched", "printer_id": record["id"]})

    def test_persistent_registry(self):
        with tempfile.TemporaryDirectory() as directory:
            first = identity.PrinterRegistry(directory)
            a = first.resolve(["mac:00:11:22:33:44:55"], register=True)
            b = first.resolve(["mac:00:11:22:33:44:56"], register=True)
            second = identity.PrinterRegistry(directory)
            self.assertNotEqual(a["printer_id"], b["printer_id"])
            self.assertEqual(second.resolve(["mac:00:11:22:33:44:55"])["printer_id"], a["printer_id"])
            self.assertEqual(second.resolve(["mac:00:11:22:33:44:56"])["printer_id"], b["printer_id"])
            self.assertEqual(second.resolve([], register=True)["status"], "manual_required")
            self.assertEqual(len(second.read()), 2)

    def test_corrupt_registry_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            registry = identity.PrinterRegistry(directory)
            Path(registry.path).write_text("invalid", encoding="utf-8")
            with self.assertRaises(ValueError):
                registry.resolve(["mac:00:11:22:33:44:55"], register=True)
            self.assertEqual(Path(registry.path).read_text(encoding="utf-8"), "invalid")

    def test_address_reuse_and_swap(self):
        with tempfile.TemporaryDirectory() as directory:
            registry = identity.PrinterRegistry(directory)
            devices = {"a": "00:11:22:33:44:55", "b": "00:11:22:33:44:56"}
            def resolve(device, address):
                info = {"network": {"wlan0": {"mac_address": devices[device],
                    "ip_addresses": [{"address": address}]}}}
                return registry.resolve(identity.hardware_evidence(info), register=True)["printer_id"]
            a = resolve("a", "192.168.1.8")
            b = resolve("b", "192.168.1.9")
            self.assertEqual(resolve("a", "192.168.1.9"), a)
            self.assertEqual(resolve("b", "192.168.1.8"), b)
            devices["c"] = "00:11:22:33:44:57"
            self.assertNotIn(resolve("c", "192.168.1.8"), (a, b))

    def test_offline_transport(self):
        def offline(printer, path):
            raise TimeoutError("offline")
        with self.assertRaises(TimeoutError):
            identity.read_hardware_identity("192.168.1.8", offline)


    def test_confirm_new_interface_preserves_uuid(self):
        with tempfile.TemporaryDirectory() as directory:
            registry = identity.PrinterRegistry(directory)
            old = ["mac:00:11:22:33:44:55", "storage:1234"]
            new = ["mac:00:11:22:33:44:56", "storage:1234"]
            key = registry.resolve(old, register=True)["printer_id"]
            self.assertEqual(registry.resolve(new, register=True)["status"], "confirmation_required")
            registry.confirm_identity(key, new)
            reopened = identity.PrinterRegistry(directory)
            self.assertEqual(reopened.resolve(new)["printer_id"], key)
            self.assertEqual(reopened.resolve(old)["printer_id"], key)
            self.assertEqual(len(reopened.read()), 1)

    def test_confirm_conflict_preserves_both_records(self):
        with tempfile.TemporaryDirectory() as directory:
            registry = identity.PrinterRegistry(directory)
            a = registry.resolve(["mac:00:11:22:33:44:55"], register=True)["printer_id"]
            registry.resolve(["mac:00:11:22:33:44:56"], register=True)
            before = Path(registry.path).read_bytes()
            with self.assertRaises(ValueError):
                registry.confirm_identity(a, ["mac:00:11:22:33:44:56"])
            self.assertEqual(Path(registry.path).read_bytes(), before)


    def test_connected_printer_dhcp_reuse(self):
        with tempfile.TemporaryDirectory() as directory:
            registry = identity.PrinterRegistry(directory)
            hardware = {"192.168.1.8": "00:11:22:33:44:55"}
            def request(address, path):
                self.assertEqual(path, "/machine/system_info")
                return {"system_info": {"network": {"wlan0": {"mac_address": hardware[address]}}}}
            first = identity.resolve_connected_printer(registry, "192.168.1.8", request, register=True)
            hardware["192.168.1.9"] = hardware["192.168.1.8"]
            hardware["192.168.1.8"] = "00:11:22:33:44:56"
            self.assertEqual(identity.resolve_connected_printer(registry, "192.168.1.8", request)["status"], "unregistered")
            self.assertEqual(identity.resolve_connected_printer(registry, "192.168.1.9", request)["printer_id"], first["printer_id"])
            self.assertEqual(len(registry.read()), 1)


    def test_legacy_migration_requires_confirmation_and_unique_owner(self):
        records = {"a": {"migrated_legacy_keys": ["old-key"]}, "b": {}}
        before = repr(records)
        plan = identity.plan_legacy_migration
        self.assertEqual(plan(records, "b", "new-key")["status"], "confirmation_required")
        self.assertEqual(plan(records, "b", "new-key", confirmed=True)["status"], "ready")
        self.assertEqual(plan(records, "a", "old-key", confirmed=True)["status"], "already_migrated")
        self.assertEqual(plan(records, "b", "old-key", confirmed=True)["status"], "conflict")
        self.assertEqual(repr(records), before)


    def test_migration_preserves_data_and_source(self):
        data = {"printers": {"old": {"hours": 123.45, "history": [{"job": "1"}]},
                             "other": {"hours": 50}},
                "checkpoints": {"old": {"end": 100}}}
        before = repr(data)
        migrated = identity.migrate_keyed_records(data, "old", "uuid", ("printers", "checkpoints"))
        self.assertEqual(migrated["printers"]["uuid"], data["printers"]["old"])
        self.assertEqual(migrated["checkpoints"]["uuid"], data["checkpoints"]["old"])
        self.assertEqual(migrated["printers"]["other"], data["printers"]["other"])
        self.assertNotIn("old", migrated["printers"])
        migrated["printers"]["uuid"]["history"].clear()
        self.assertEqual(repr(data), before)

    def test_migration_rejects_existing_destination(self):
        data = {"printers": {"old": {"hours": 10}, "uuid": {"hours": 20}}}
        before = repr(data)
        with self.assertRaises(ValueError):
            identity.migrate_keyed_records(data, "old", "uuid", ("printers",))
        self.assertEqual(repr(data), before)


    def test_migration_journal_recovery(self):
        records = {"uuid": {"hardware_evidence": ["mac:00:11:22:33:44:55"]}}
        changes = {"extruders": {"before": {"old": {"hours": 100}},
                                 "after": {"uuid": {"hours": 100}}}}
        journal = identity.prepare_migration_journal(records, "uuid", "old", changes, confirmed=True)
        self.assertEqual(journal["status"], "prepared")
        self.assertNotIn("migrated_legacy_keys", records["uuid"])
        self.assertEqual(journal["printer_registry"]["after"]["uuid"]["migrated_legacy_keys"], ["old"])
        snapshots = journal["changes"]["extruders"]
        self.assertEqual(identity.migration_recovery_action(snapshots["before"], snapshots), "apply")
        self.assertEqual(identity.migration_recovery_action(snapshots["after"], snapshots), "already_applied")
        self.assertEqual(identity.migration_recovery_action({"uuid": {"hours": 101}}, snapshots), "conflict")
        changes["extruders"]["after"]["uuid"]["hours"] = 0
        self.assertEqual(snapshots["after"]["uuid"]["hours"], 100)


    def test_persistent_migration_resumes_after_partial_write(self):
        with tempfile.TemporaryDirectory() as directory:
            records = {"uuid": {}}
            changes = {"extruders": {"before": {"old": 100}, "after": {"uuid": 100}},
                       "nozzles": {"before": {"old": 50}, "after": {"uuid": 50}}}
            journal = identity.prepare_migration_journal(records, "uuid", "old", changes, confirmed=True)
            store = identity.MigrationJournal(directory)
            store.prepare(journal)
            state = {"extruders": {"old": 100}, "nozzles": {"old": 50}, "printer_registry": records}
            readers = {key: lambda key=key: state[key] for key in state}
            writes = []
            def write(key, value):
                writes.append(key)
                state[key] = value
            writers = {key: lambda value, key=key: write(key, value) for key in state}
            def interrupted(value):
                raise OSError("simulated interruption")
            with self.assertRaises(OSError):
                store.recover(readers, dict(writers, nozzles=interrupted))
            self.assertEqual(state["extruders"], {"uuid": 100})
            self.assertEqual(state["printer_registry"], records)
            self.assertIsNotNone(store.read())
            reopened = identity.MigrationJournal(directory)
            self.assertEqual(reopened.recover(readers, writers), "completed")
            self.assertEqual(writes.count("extruders"), 1)
            self.assertEqual(state["nozzles"], {"uuid": 50})
            self.assertEqual(state["printer_registry"]["uuid"]["migrated_legacy_keys"], ["old"])
            self.assertIsNone(reopened.read())

    def test_persistent_migration_conflict_blocks_all_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            records = {"uuid": {}}
            changes = {"extruders": {"before": {"old": 100}, "after": {"uuid": 100}},
                       "nozzles": {"before": {"old": 50}, "after": {"uuid": 50}}}
            store = identity.MigrationJournal(directory)
            store.prepare(identity.prepare_migration_journal(records, "uuid", "old", changes, confirmed=True))
            readers = {"extruders": lambda: {"old": 100}, "nozzles": lambda: {"old": 51},
                       "printer_registry": lambda: records}
            self.assertEqual(store.recover(readers, {}), "conflict")
            self.assertIsNotNone(store.read())


    def test_coordinator_holds_locks_and_requires_confirmation(self):
        from contextlib import contextmanager
        with tempfile.TemporaryDirectory() as directory:
            held = []
            @contextmanager
            def lock(name):
                held.append(name)
                try:
                    yield
                finally:
                    held.remove(name)
            state = {"printer_registry": {"uuid": {}}, "extruders": {"old": 100}}
            def read(name):
                self.assertEqual(held, ["printer", "extruder"])
                return state[name]
            def write(name, value):
                self.assertEqual(held, ["printer", "extruder"])
                state[name] = value
            readers = {name: lambda name=name: read(name) for name in state}
            writers = {name: lambda value, name=name: write(name, value) for name in state}
            coordinator = identity.MigrationCoordinator(identity.MigrationJournal(directory),
                [], readers, writers)
            class Lock:
                def __init__(self, name):
                    self.name = name
                def __enter__(self):
                    self.context = lock(self.name)
                    return self.context.__enter__()
                def __exit__(self, *args):
                    return self.context.__exit__(*args)
            coordinator.locks = (Lock("printer"), Lock("extruder"))
            transform = {"extruders": lambda data: {"uuid": data["old"]}}
            self.assertEqual(coordinator.migrate("uuid", "old", transform), "confirmation_required")
            self.assertEqual(state["extruders"], {"old": 100})
            self.assertEqual(coordinator.migrate("uuid", "old", transform, confirmed=True), "completed")
            self.assertEqual(state["extruders"], {"uuid": 100})
            self.assertEqual(held, [])
            self.assertEqual(coordinator.migrate("uuid", "old", transform, confirmed=True), "already_migrated")


    def test_nozzle_history_migration_preserves_inventory_and_other_printers(self):
        import copy
        data = {"nozzles": [{"id": "A", "hours": 123.45}],
                "assignments": {"S1": "A"},
                "assignment_history": [{"slot": "S1", "nozzle_id": "A", "time": 1}],
                "history_checkpoints": {"old": {"last_processed_job_id": "001"},
                                        "other": {"last_processed_job_id": "002"}},
                "usage_jobs": [{"job_key": "old:001", "nozzle_id": "A", "estimated_hours": 1},
                               {"job_key": "other:001", "nozzle_id": "A", "estimated_hours": 2}]}
        original = copy.deepcopy(data)
        migrated = identity.migrate_nozzle_history(data, "old", "uuid")
        self.assertEqual(data, original)
        for key in ("nozzles", "assignments", "assignment_history"):
            self.assertEqual(migrated[key], original[key])
        self.assertEqual(migrated["history_checkpoints"]["uuid"], original["history_checkpoints"]["old"])
        self.assertNotIn("old", migrated["history_checkpoints"])
        self.assertEqual(migrated["history_checkpoints"]["other"], original["history_checkpoints"]["other"])
        self.assertEqual(migrated["usage_jobs"][0], dict(original["usage_jobs"][0], job_key="uuid:001"))
        self.assertEqual(migrated["usage_jobs"][1], original["usage_jobs"][1])

    def test_nozzle_history_migration_rejects_job_collision(self):
        data = {"usage_jobs": [{"job_key": "old:001"}, {"job_key": "uuid:001"}]}
        with self.assertRaises(ValueError):
            identity.migrate_nozzle_history(data, "old", "uuid")
        self.assertEqual(data["usage_jobs"][0]["job_key"], "old:001")
