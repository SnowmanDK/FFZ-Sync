"""Exercise the actual runtime guard without loading Orca."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace


class MaintenanceWriteGuardTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[1] / "FFZSync/__init__.py"
        names = {"_require_legacy_maintenance_writable"}
        nodes = [node for node in ast.parse(source.read_text(encoding="utf-8")).body
                 if isinstance(node, ast.FunctionDef) and node.name in names]
        self.pending = None
        self.registry = {}
        self.ns = dict(USER_CONFIG_DIR="unused",
                       MigrationJournal=lambda _: SimpleNamespace(read=lambda: self.pending),
                       _component_registry=SimpleNamespace(read=lambda: self.registry))
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), self.ns)
        self.guard = self.ns["_require_legacy_maintenance_writable"]

    def test_unmigrated_registry_allows_legacy_write(self):
        self.guard()

    def test_pending_journal_blocks_write(self):
        self.pending = {"status": "prepared"}
        with self.assertRaisesRegex(ValueError, "pending"):
            self.guard()

    def test_completed_import_blocks_legacy_write(self):
        self.registry = {"legacy_imports": {"printer": True}}
        with self.assertRaisesRegex(ValueError, "disabled"):
            self.guard()

    def test_registry_read_failure_blocks_write(self):
        def corrupt():
            raise ValueError("Invalid registry")
        self.ns["_component_registry"].read = corrupt
        with self.assertRaisesRegex(ValueError, "Invalid registry"):
            self.guard()
