"""Provider-neutral ingestion. Adapters receive only private staging paths."""
import hashlib
import json
import re
import sqlite3
import tempfile
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

ROOT = Path(__file__).resolve().parents[1]


class TransientError(Exception):
    """Only retriable acquisition errors should use this exception."""


class Adapter(Protocol):
    provider: str
    revision: str

    def acquire(self, folder: Path) -> dict:
        """Write a complete input set. Return filename -> stable source label."""
        ...

    def build(self, inputs: Path, output: Path) -> None:
        """Reject invalid inputs and produce candidate files."""
        ...

    def validate(self, output: Path) -> dict:
        """Raise on integrity failure. Return JSON metrics including coverage."""
        ...


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def inventory(folder):
    files = {}
    for path in folder.rglob("*"):
        if path.is_symlink():
            raise ValueError("Linked inputs are unsupported")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError("Expected regular files")
        h = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1048576), b""):
                h.update(block)
        files[path.relative_to(folder).as_posix()] = {
            "bytes": path.stat().st_size, "sha256": h.hexdigest()
        }
    if not files or not any(x["bytes"] for x in files.values()):
        raise ValueError("Empty snapshot")
    return files


def publish(stage, destination, expected):
    if destination.is_symlink():
        raise ValueError("Linked destination")
    if destination.exists():
        if inventory(destination) != expected:
            raise ValueError("Stored snapshot differs from manifest")
    else:
        stage.rename(destination)


class Store:
    def __init__(self, root=ROOT):
        root = Path(root).resolve()
        config = json.loads((root / "config/project.json").read_text())
        paths = []
        for key in ("sources", "canonical", "releases"):
            value = config["paths"][key]
            if not re.fullmatch(r"data/[a-zA-Z0-9_-]+", value):
                raise ValueError("Expected a direct child of data/")
            path = root / value
            if path.resolve() != path or path in paths:
                raise ValueError("Linked or overlapping data directories")
            paths.append(path)
        self.sources, self.canonical, self.releases = paths
        self.version = (root / "VERSION").read_text().strip()

    @contextmanager
    def connection(self, write=False):
        db = self.releases / "registry.sqlite"
        if db.is_symlink():
            raise ValueError("Linked registry")
        if write:
            for folder in (self.sources, self.canonical, self.releases):
                folder.mkdir(parents=True, exist_ok=True)
        elif not db.exists():
            raise LookupError("No releases installed")
        with closing(sqlite3.connect(db, timeout=5)) as con, con:
            if write:
                con.execute("CREATE TABLE IF NOT EXISTS releases(id TEXT PRIMARY KEY, manifest TEXT)")
                con.execute("CREATE TABLE IF NOT EXISTS active(provider TEXT PRIMARY KEY, id TEXT)")
                con.execute("BEGIN IMMEDIATE")
            yield con

    def _read(self, con, provider, release=None):
        if release is None:
            row = con.execute("SELECT id FROM active WHERE provider=?", (provider,)).fetchone()
            if not row:
                raise LookupError(provider)
            release = row[0]
        row = con.execute("SELECT manifest FROM releases WHERE id=?", (release,)).fetchone()
        if not row:
            raise LookupError(release)
        m = json.loads(row[0])
        if m["provider"] != provider or digest(m) != release:
            raise ValueError("Wrong provider or damaged manifest")
        for key, base in (("inputs", self.sources), ("outputs", self.canonical)):
            folder = base / digest(m[key])
            if folder.is_symlink() or inventory(folder) != m[key]:
                raise ValueError("Snapshot verification failed")
        return dict(m, id=release)

    def current(self, provider):
        with self.connection() as con:
            return self._read(con, provider)

    def history(self, provider):
        with self.connection() as con:
            return [key for key, data in con.execute(
                "SELECT id, manifest FROM releases ORDER BY rowid DESC"
            ) if json.loads(data)["provider"] == provider]

    def folder(self, manifest, *, raw=False):
        if raw:
            return self.sources / digest(manifest["inputs"])
        return self.canonical / digest(manifest["outputs"])

    def activate(self, provider, release):
        """Explicit rollback or reactivation of an already verified snapshot."""
        with self.connection(write=True) as con:
            m = self._read(con, provider, release)
            con.execute("INSERT OR REPLACE INTO active VALUES (?,?)", (provider, m["id"]))
            return m

    def ingest(self, adapter, attempts=3):
        if not 1 <= attempts <= 5 or not adapter.provider or not adapter.revision:
            raise ValueError("Expected provider, revision and 1–5 attempts")
        with self.connection(write=True) as con, \
                tempfile.TemporaryDirectory(dir=self.sources) as raw, \
                tempfile.TemporaryDirectory(dir=self.canonical) as built:
            for attempt in range(attempts):
                src = Path(raw) / str(attempt)
                src.mkdir()
                try:
                    labels = adapter.acquire(src)
                    break
                except TransientError:
                    if attempt + 1 == attempts:
                        raise
                    time.sleep(0.1 * 2**attempt)
            inputs = inventory(src)
            if set(labels) != set(inputs) or not all(isinstance(v, str) and v for v in labels.values()):
                raise ValueError("Every input requires a source label")
            identity = dict(provider=adapter.provider, revision=adapter.revision,
                            engine=self.version, sources=labels, inputs=inputs)
            row = con.execute("SELECT id FROM active WHERE provider=?", (adapter.provider,)).fetchone()
            if row:
                prior = self._read(con, adapter.provider, row[0])
                if all(prior[k] == v for k, v in identity.items()):
                    return prior
            # A previously imported version may have been rolled back.
            for key, data in con.execute("SELECT id, manifest FROM releases"):
                saved = json.loads(data)
                if all(saved[k] == v for k, v in identity.items()):
                    restored = self._read(con, adapter.provider, key)
                    con.execute("INSERT OR REPLACE INTO active VALUES (?,?)", (adapter.provider, key))
                    return restored
            retrieved = now()
            dst = Path(built) / "candidate"
            dst.mkdir()
            adapter.build(src, dst)
            checks = adapter.validate(dst)
            if not isinstance(checks, dict) or not checks or inventory(src) != inputs:
                raise ValueError("Missing validation report or modified source")
            outputs = inventory(dst)
            manifest = dict(identity, retrieved_at=retrieved, validated_at=now(),
                            outputs=outputs, checks=checks)
            release = digest(manifest)
            publish(src, self.sources / digest(inputs), inputs)
            publish(dst, self.canonical / digest(outputs), outputs)
            con.execute("INSERT INTO releases VALUES (?,?)", (release, json.dumps(manifest)))
            con.execute("INSERT OR REPLACE INTO active VALUES (?,?)", (adapter.provider, release))
            return self._read(con, adapter.provider, release)
