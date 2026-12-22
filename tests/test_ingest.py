import hashlib
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from pipelines.ingest import ROOT, Store, TransientError
from pipelines.local import LocalBundle


class Ingestion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT, prefix=".audit-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "config").mkdir()
        for name in ("VERSION", "config/project.json"):
            shutil.copyfile(ROOT / name, self.root / name)
        self.store = Store(self.root)
        self.file = self.root / "sample.csv"
        self.first = self.store.ingest(self.bundle())

    def bundle(self, data="1,A\n", provider="demo"):
        self.file.write_text("id,name\n" + data)
        hashes = {self.file.name: hashlib.sha256(self.file.read_bytes()).hexdigest()}
        return LocalBundle(provider, self.root, hashes, {self.file.name: ["id"]})

    def test_repeat_and_replay(self):
        self.assertEqual(self.first, self.store.ingest(self.bundle()))
        self.assertEqual(self.store.history("demo"), [self.first["id"]])
        self.file.unlink()
        replay = LocalBundle("demo", self.store.folder(self.first, raw=True),
                             {self.file.name: self.first["inputs"][self.file.name]["sha256"]},
                             {self.file.name: ["id"]})
        self.assertEqual(self.store.ingest(replay), self.first)
        self.assertEqual(self.first["checks"]["sample.csv"]["rows"], 1)

    def test_new_snapshot_and_rollback(self):
        second = self.store.ingest(self.bundle("1,A\n2,B\n"))
        self.assertEqual(self.store.history("demo"), [second["id"], self.first["id"]])
        self.store.activate("demo", self.first["id"])
        self.assertEqual(self.store.current("demo"), self.first)
        with self.assertRaises(ValueError):
            self.store.activate("other", second["id"])

        self.assertEqual(self.store.ingest(self.bundle("1,A\n2,B\n")), second)
        self.assertEqual(len(self.store.history("demo")), 2)

    def test_failed_first_import(self):
        fresh = self.root / "fresh"
        fresh.mkdir()
        shutil.copytree(self.root / "config", fresh / "config")
        shutil.copyfile(self.root / "VERSION", fresh / "VERSION")
        store = Store(fresh)
        with self.assertRaises(ValueError):
            store.ingest(self.bundle(",bad\n"))
        with self.assertRaises(LookupError):
            store.current("demo")
        self.assertEqual(store.history("demo"), [])

    def test_bad_updates_leave_current_intact(self):
        for data in ("", "1,A\n1,B\n", ",A\n", "1,A,B\n"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.store.ingest(self.bundle(data))
        bad = self.bundle()
        self.file.write_text("changed")
        with self.assertRaisesRegex(ValueError, "Checksum"):
            self.store.ingest(bad)
        self.assertEqual(self.store.current("demo"), self.first)

    def test_retry_isolation_and_limit(self):
        adapter = self.bundle("2,B\n")
        acquire = adapter.acquire

        def flaky(folder):
            if folder.name == "0":
                (folder / "partial").touch()
                raise TransientError()
            return acquire(folder)

        adapter.acquire = flaky
        second = self.store.ingest(adapter)
        self.assertNotIn("partial", second["inputs"])
        with patch.object(adapter, "acquire", side_effect=TransientError) as attempt:
            with self.assertRaises(TransientError):
                self.store.ingest(adapter, attempts=2)
            self.assertEqual(attempt.call_count, 2)
        self.assertEqual(self.store.current("demo"), second)

    def test_interruption_after_pointer_change(self):
        with patch.object(self.store, "_read", side_effect=[self.first, OSError("interrupted")]):
            with self.assertRaises(OSError):
                self.store.ingest(self.bundle("2,B\n"))
        self.assertEqual(self.store.current("demo"), self.first)
        self.assertEqual(len(self.store.history("demo")), 1)
        self.assertNotEqual(self.store.ingest(self.bundle("2,B\n")), self.first)

    def test_corrupt_snapshot_cannot_be_reactivated(self):
        second = self.store.ingest(self.bundle("2,B\n"))
        (self.store.folder(self.first) / self.file.name).write_text("changed")
        with self.assertRaises(ValueError):
            self.store.activate("demo", self.first["id"])
        self.assertEqual(self.store.current("demo"), second)

    def test_multiple_inputs_and_provider_isolation(self):
        zip_path = self.root / "test.zip"
        with zipfile.ZipFile(zip_path, "w") as z:
            z.writestr("data.json", "{}")
        adapter = self.bundle(provider="another")
        adapter.hashes[zip_path.name] = hashlib.sha256(zip_path.read_bytes()).hexdigest()
        release = self.store.ingest(adapter)
        self.assertEqual(release["checks"]["test.zip"]["members"], 1)
        self.assertEqual(self.store.current("demo"), self.first)

    def test_input_traversal(self):
        with self.assertRaises(ValueError):
            self.store.ingest(LocalBundle("demo", self.root, {"../bad.csv": "bad"}))

    def test_relocated_registry(self):
        moved = self.root / "new location"
        moved.mkdir()
        for name in ("config", "data"):
            shutil.copytree(self.root / name, moved / name)
        shutil.copyfile(self.root / "VERSION", moved / "VERSION")
        self.assertEqual(Store(moved).current("demo"), self.first)
