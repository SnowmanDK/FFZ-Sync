import importlib.util
from pathlib import Path
import unittest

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
