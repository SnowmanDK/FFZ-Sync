
import ast
import datetime
import hashlib
import io
from pathlib import Path
import secrets
import unittest
from unittest.mock import Mock
import urllib.request


class CheckpointCacheTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "FFZSync" / "__init__.py"
        names = {"_verify_checkpoint_gcode", "_live_session_cache", "_progress_session"}
        functions = [node for node in ast.parse(path.read_text(encoding="utf-8")).body
                     if isinstance(node, ast.FunctionDef) and node.name in names]
        self.download = Mock(side_effect=lambda *args, **kwargs: io.BytesIO(self.content))
        self.revision = Mock(return_value=100.25)
        self.job = Mock(return_value=("001", 50))
        self.namespace = {
            "hashlib": hashlib, "secrets": secrets, "datetime": datetime,
            "urllib": Mock(parse=urllib.parse, request=Mock(Request=urllib.request.Request,
                                                            urlopen=self.download)),
            "_checkpoint_sessions": {}, "_live_estimate_cache": {},
            "_checkpoint_file_revision": self.revision, "_checkpoint_active_job": self.job,
        }
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), self.namespace)
        self.content = b"G1 X1"
        self.snapshot = dict(filename="part.gcode", file_size=5, file_position=2, captured_at=100,
                             total_duration=50, moonraker_job_id="001", moonraker_job_start=50)

    def verify(self):
        session = self.namespace["_progress_session"]("printer-uuid", self.snapshot)
        cache = self.namespace["_live_session_cache"]("printer-uuid", session, self.snapshot)
        return self.namespace["_verify_checkpoint_gcode"]("printer", self.snapshot, session, cache)

    def test_same_verified_job_and_revision_use_one_download(self):
        expected = hashlib.sha256(self.content).hexdigest()
        self.assertEqual(self.verify(), expected)
        self.assertEqual(self.verify(), expected)
        self.assertEqual(self.download.call_count, 1)

    def test_new_job_downloads_even_at_same_path_size_and_revision(self):
        earlier = self.verify()
        self.content = b"G1 X2"
        self.snapshot.update(moonraker_job_id="002", moonraker_job_start=100, captured_at=150)
        self.job.return_value = ("002", 100)
        self.assertNotEqual(self.verify(), earlier)
        self.assertEqual(self.download.call_count, 2)

    def test_same_size_overwrite_invalidates_current_job(self):
        self.assertTrue(self.verify())
        self.revision.return_value = 101.25
        self.content = b"G1 X2"
        self.assertIsNone(self.verify())
        self.assertIsNone(self.verify())
        self.assertEqual(self.download.call_count, 2)

    def test_missing_revision_requires_bytes(self):
        self.revision.return_value = None
        self.assertEqual(self.verify(), self.verify())
        self.assertEqual(self.download.call_count, 2)

    def test_revision_changed_during_download(self):
        self.revision.side_effect = [100.25, 100.5]
        self.assertIsNone(self.verify())

