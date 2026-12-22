import tempfile
import unittest
from pathlib import Path

from distribution.__main__ import files, install, PROVIDERS


class DistributionTests(unittest.TestCase):
    def test_unsafe_members(self):
        for name in ("../file", "/file", "folder//file", "C:drive", "a\\b", "FILE"):
            providers = {p: {"inputs":{"file":{},name:{}}, "outputs":{}} for p in PROVIDERS}
            with self.assertRaises(ValueError):
                list(files({"format":1,"providers":providers}))

    def test_wrong_checksum_before_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"data.zip"
            path.write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "checksum"):
                install(None, path)
