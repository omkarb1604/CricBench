import importlib.util
import tempfile
import unittest
from pathlib import Path

from pipelines.ingest import ROOT


@unittest.skipUnless(importlib.util.find_spec("duckdb"), "Requires DuckDB")
class AuctionTests(unittest.TestCase):
    def test_season_specific_role_and_rtm(self):
        import duckdb
        from pipelines.auction import install_views
        with duckdb.connect() as db:
            db.execute("""
                create table auction_players as select * from (values
                    (2026,1,'A','Bat','unsold',NULL,0),
                    (2027,1,'A','All','rtm','X',1),
                    (2027,2,'B','Bat','sold','Y',0),
                    (2027,3,'C','Bat','no_recorded_result',NULL,0))
                    t(season,cricbuzz_player_id,player,role,status,team,published_bid_rows);
                create table bids as select 2027 season, 1 cricbuzz_player_id
            """)
            install_views(db)
            self.assertEqual(db.execute("select count(*),countif(has_published_bids) from purchases").fetchone(), (2,1))
            self.assertEqual(db.execute("select auction_role,buying_team from bid_history").fetchall(), [('All','X')])

    def test_archive_guard(self):
        from pipelines.auction import ARCHIVE, Auction
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            path = Path(folder)
            (path / ARCHIVE).write_bytes(b"invalid")
            with self.assertRaisesRegex(ValueError, "Unrecognised"):
                Auction(path / ARCHIVE).build(path, path)

    def test_duplicate_counts_matter(self):
        import duckdb
        from pipelines.auction import compare
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            original = Path(folder) / "original.db"
            with duckdb.connect(str(original)) as db:
                db.execute("create table x as select 1 as i")
            with duckdb.connect() as db:
                db.execute("create table x as select 1 as i union all select 1")
                with self.assertRaisesRegex(ValueError, "Extra rows"):
                    compare(db, original)
