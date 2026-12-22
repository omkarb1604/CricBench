"""Offline import of a named, checksum-pinned set of CSV or ZIP inputs."""
import csv
import shutil
import zipfile
from pathlib import Path

from .ingest import digest, inventory


class LocalBundle:
    def __init__(self, provider, folder, hashes, keys=None):
        self.provider = provider
        self.folder = Path(folder)
        self.hashes = dict(hashes)
        self.keys = keys or {}
        self.revision = "local-v1-" + digest(self.keys)

    def acquire(self, folder):
        labels = {}
        for name in self.hashes:
            if Path(name).name != name or ":" in name or "\\" in name:
                raise ValueError("Expected a plain filename")
            source = self.folder / name
            if source.is_symlink() or not source.is_file():
                raise ValueError("Expected a regular source file")
            shutil.copyfile(source, folder / name)
            labels[name] = "local:" + name
        if {k: v["sha256"] for k, v in inventory(folder).items()} != self.hashes:
            raise ValueError("Checksum mismatch")
        return labels

    def build(self, inputs, output):
        for name in self.hashes:
            shutil.copyfile(inputs / name, output / name)

    def validate(self, output):
        report = {}
        for path in output.iterdir():
            if path.suffix.lower() == ".zip":
                with zipfile.ZipFile(path) as bundle:
                    if not any(f.file_size for f in bundle.infolist()) or bundle.testzip():
                        raise ValueError("Invalid ZIP")
                    report[path.name] = {"members": len(bundle.infolist())}
                continue
            if path.suffix.lower() != ".csv" or not self.keys.get(path.name):
                raise ValueError("CSV requires explicit key columns")
            seen = set()
            with path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.reader(stream, strict=True)
                header = next(reader, [])
                if len(header) != len(set(header)):
                    raise ValueError("Duplicate columns")
                indexes = [header.index(k) for k in self.keys[path.name]]
                for row in reader:
                    if len(row) != len(header):
                        raise ValueError("Wrong field count")
                    key = tuple(row[i].strip() for i in indexes)
                    if not all(key) or key in seen:
                        raise ValueError("Missing or duplicate key")
                    seen.add(key)
            if not seen:
                raise ValueError("No records")
            report[path.name] = {"rows": len(seen)}
        return report
