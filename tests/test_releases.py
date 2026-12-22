import importlib.util
import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipelines.ingest import ROOT, Store

if importlib.util.find_spec("duckdb"):
    import duckdb
    from engine.releases import active, capture, changes, load, replay, rollback


class Fixture:
    revision = "fixture"

    def __init__(self, provider, value):
        self.provider = provider
        self.value = value

    def acquire(self, path):
        (path/"parent.json").write_text(json.dumps({"id":str(self.value)}))
        return {"parent.json":"test"}

    def build(self, inputs, output):
        with duckdb.connect(str(output/(self.provider+".duckdb"))) as db:
            db.execute("create table example as select ? as id",[self.value])
            if self.provider == "auction":
                db.execute("""
                    create table auction_players as select 2027 season,1 cricbuzz_player_id,
                    'A' player,'Bat' as role,'sold' as status,'X' team,1 published_bid_rows;
                    create table bids as select 2027 season,1 cricbuzz_player_id
                """)

    def validate(self, output):
        return {"value":self.value}


@unittest.skipUnless(importlib.util.find_spec("duckdb"),"Requires DuckDB")
class Releases(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT,prefix=".audit-")
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name)
        (path/"config").mkdir()
        for name in ("VERSION","config/project.json"):
            shutil.copyfile(ROOT/name,path/name)
        self.s = Store(path)

    def install(self,value):
        for p in ("auction","tracking"):
            self.s.ingest(Fixture(p,value))
        return capture(self.s)

    def current(self):
        with self.s.connection() as con:
            return active(con)

    def test_replay_diff_and_rollback(self):
        first = self.install(1)
        self.assertEqual(first,capture(self.s))
        old = self.current()
        second = self.install(2)
        with self.s.connection() as con:
            diff = changes(load(con,first),load(con,second))
            self.assertEqual(diff["tracking"]["inputs"],["parent.json"])
            self.assertEqual(diff["auction"]["checks"],[{"value":1},{"value":2}])
        with replay(first,"auction",self.s) as db:
            self.assertEqual(db.sql("from example").fetchone(),(1,))
            with self.assertRaises(duckdb.Error):
                db.execute("delete from example")
        self.assertEqual(second,capture(self.s))
        rollback(self.s,first)
        self.assertEqual(self.current(),old)
        rollback(self.s,second)
        self.assertEqual(second,capture(self.s))

    def test_damage_rejected(self):
        first = self.install(1)
        raw = self.s.folder(self.s.current("tracking"),raw=True)
        self.install(2)
        current = self.current()
        (raw/"parent.json").write_text("changed")
        with self.assertRaisesRegex(ValueError,"verification failed"):
            rollback(self.s,first)
        self.assertEqual(current,self.current())

    def test_partial_activation_reverted(self):
        first = self.install(1)
        self.install(2)
        current = self.current()
        with self.s.connection(write=True) as con:
            con.execute("""create trigger fail_second before update on active
                when old.provider='tracking' begin select raise(abort,'simulated failure'); end""")
        with self.assertRaises(sqlite3.IntegrityError):
            rollback(self.s,first)
        self.assertEqual(current,self.current())

    def test_incompatible_and_tampered(self):
        self.s.ingest(Fixture("auction",1))
        key = capture(self.s)
        with patch("engine.releases.versions",return_value={}):
            with self.assertRaisesRegex(ValueError,"matching engine"):
                rollback(self.s,key)
        self.s.ingest(Fixture("tracking",1))
        with self.assertRaisesRegex(ValueError,"Provider set"):
            rollback(self.s,key)
        with self.s.connection(write=True) as con:
            con.execute("update bundles set manifest='{}'")
        with self.assertRaisesRegex(ValueError,"Damaged"):
            rollback(self.s,key)

    def test_missing_parent_and_empty(self):
        with self.assertRaisesRegex(ValueError,"at least one"):
            capture(self.s)
        self.s.ingest(Fixture("players",1))
        with self.assertRaisesRegex(ValueError,"exact Cricsheet parent"):
            capture(self.s)
