"""Independent, offline IPL auction baseline."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import duckdb

from pipelines.ingest import Store

HERE = Path(__file__).resolve().parent
REFERENCE = HERE / "baseline.json"
ARCHIVE = "build_snapshot.zip"
SHA256 = "0275c70b35c54d1e517bbaa0c05cd2580a23f2daad28d6548c8608295e739eeb"
DB = "auction.duckdb"


def connect():
    store = Store()
    db = duckdb.connect(str(store.folder(store.current("auction")) / DB), read_only=True)
    install_views(db)
    return db


def install_views(db):
    db.execute("""
        CREATE TEMP VIEW player_seasons AS
        SELECT * RENAME (role AS auction_role),
               status IN ('sold','rtm') AS is_purchase,
               published_bid_rows > 0 AS has_published_bids
        FROM auction_players;
        CREATE TEMP VIEW purchases AS
        SELECT * FROM player_seasons WHERE is_purchase;
        CREATE TEMP VIEW bid_history AS
        SELECT b.*, p.player, p.auction_role, p.status, p.team AS buying_team
        FROM bids b LEFT JOIN player_seasons p USING (season, cricbuzz_player_id)
    """)


def fingerprint(db):
    # Version-specific regression checks for the pinned DuckDB release.
    return {name: list(db.execute(f'SELECT count(*), bit_xor(hash(t)), '
                                  f'sum(hash(t)::hugeint) FROM "{name}" t').fetchone())
            for name, in db.execute("show tables").fetchall()}


def compare(db, original):
    path = str(Path(original).resolve()).replace("'", "''")
    db.execute(f"ATTACH '{path}' AS original (READ_ONLY)")
    try:
        names = db.execute("select table_name from information_schema.tables "
                           "where table_catalog='original' and table_schema='main'").fetchall()
        if sorted(names) != sorted(db.execute("select table_name from information_schema.tables where table_catalog=current_database() and table_schema='main'").fetchall()):
            raise ValueError("Relation inventory mismatch")
        for name, in names:
            safe = name.replace('"', '""')
            a, b = f'main."{safe}"', f'original.main."{safe}"'
            if db.execute(f"describe {a}").fetchall() != db.execute(f"describe {b}").fetchall():
                raise ValueError(f"Schema mismatch in {name}")
            for left, right in ((a, b), (b, a)):
                if db.execute(f"select * from (from {left} except all from {right}) limit 1").fetchone():
                    raise ValueError(f"Extra rows in {left}")
        return len(names)
    finally:
        db.execute("detach original")


class Auction:
    provider = "auction"
    revision = hashlib.sha256(Path(__file__).read_bytes() + REFERENCE.read_bytes()).hexdigest()

    def __init__(self, archive):
        self.archive = Path(archive)

    def acquire(self, folder):
        shutil.copyfile(self.archive, folder / ARCHIVE)
        return {ARCHIVE: "IPL 2008-2027 frozen auction build"}

    def build(self, inputs, output):
        archive = inputs / ARCHIVE
        # This archive contains executable Python. Only run the audited copy.
        if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
            raise ValueError("Unrecognised auction archive")
        with tempfile.TemporaryDirectory(dir=output) as work:
            with zipfile.ZipFile(archive) as z:
                z.extractall(work)
            for script in ("build.py", "finish.py", "export27.py"):
                subprocess.run([sys.executable, "-B", script, DB], cwd=work, check=True)
            shutil.move(str(Path(work) / DB), output / DB)

    @staticmethod
    def validate(output):
        with duckdb.connect(str(output / DB), read_only=True) as db:
            actual = fingerprint(db)
            expected = json.loads(REFERENCE.read_text())
            changed = sorted(k for k in actual.keys() | expected.keys()
                             if actual.get(k) != expected.get(k))
            if changed:
                raise ValueError(f"Auction baseline mismatch in {changed}")
            keys, sales = db.execute("""
                select count(distinct (season,cricbuzz_player_id)),
                       countif(status in ('sold','rtm'))
                from auction_players where cricbuzz_player_id is not null
            """).fetchone()
            if keys != 7541 or sales != 1719 or actual["bids"][0] != 13754:
                raise ValueError("Unexpected player keys, sales or bids")
            return dict(relations=len(actual), player_seasons=keys, sales=sales,
                        bids=actual["bids"][0])
