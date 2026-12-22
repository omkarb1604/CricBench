"""Small offline tests independent of the private snapshot."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from pipelines.ingest import ROOT
from pipelines.cricsheet.player_identity import load_style_overrides

HAS_DEPS = all(importlib.util.find_spec(name) for name in ("duckdb", "pandas", "yaml"))


class FrozenInputs(unittest.TestCase):
    def test_relative_pins(self):
        spec = json.loads((ROOT / "config/cricsheet.json").read_text())
        self.assertEqual(len(spec["files"]), 22)
        for name, sha in spec["files"].items():
            self.assertFalse(Path(name).is_absolute())
            self.assertNotIn("..", Path(name).parts)
            self.assertRegex(sha, "^[a-f0-9]{64}$")

    def test_duplicate_override_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".audit-") as d:
            path = Path(d) / "overrides.csv"
            path.write_text("cricsheet_id,source,batting_code,bowling_code\n" +
                            "a0000001,fixture,L,\n" * 2)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                load_style_overrides(path)


@unittest.skipUnless(HAS_DEPS, "Install requirements.txt for cricket parser tests")
class CricketParser(unittest.TestCase):
    def test_styles_normalised_without_changing_names(self):
        import duckdb
        from pipelines.cricsheet.builder import load_csv_table
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".audit-") as d, duckdb.connect() as db:
            path = Path(d) / "styles.csv"
            path.write_text("player,striker_batting_hand,non_striker_batting_hand,bowler_bowling_type\n"
                            "nan,nan,nan,nan\nSmith,Left,Right,Left Arm Orthodox\n")
            load_csv_table(db, "sample", [path])
            self.assertEqual(db.execute("from sample order by player desc").fetchall(), [
                ("nan", None, None, None), ("Smith", "Left", "Right", "Left Arm Orthodox")])

    def test_numeric_id_preserved(self):
        from pipelines.cricsheet.player_identity import archive_player_usage
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".audit-") as d:
            path = Path(d) / "fixture.zip"
            with ZipFile(path, "w") as archive:
                archive.writestr("1.yaml", """info:
  players:
    Alpha: [Taylor]
  registry:
    people:
      Taylor: 00123456
innings:
""")
            self.assertIn("00123456", archive_player_usage(path)["Taylor"])

    def test_incorrect_archive_rejected_before_parsing(self):
        from pipelines.cricsheet.provider import Cricsheet
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".audit-") as d:
            src = Path(d)
            adapter = Cricsheet(src)
            adapter.spec["files"] = {"bad.zip": "0" * 64}
            (src / "bad.zip").write_bytes(b"invalid")
            with self.assertRaisesRegex(ValueError, "checksum"):
                adapter.acquire(src / "copy")

    def test_both_dismissals_kept(self):
        from pipelines.cricsheet.parser import _parse_yaml_match
        delivery = {"actual_delivery": "0.1", "wicket": [
            {"player_out": "A", "kind": "retired hurt"},
            {"player_out": "B", "kind": "run out"}]}
        match = {"info": {"teams": ["Alpha", "Beta"], "dates": ["2026-02-01"]},
                 "innings": [{"first": {"team": "Alpha", "deliveries": [{"0.1": delivery}]}}]}
        _, _, balls = _parse_yaml_match(match, "1", "fixture")
        self.assertEqual(balls[0]["player_dismissed"], "A")
        self.assertEqual(balls[0]["other_player_dismissed"], "B")

    def test_bowler_credit(self):
        from pipelines.cricsheet.parser import credited_wickets
        for kind in ("caught", "caught and bowled", "bowled", "lbw", "hit wicket", "stumped"):
            self.assertEqual(credited_wickets(kind, "run out"), 1)
            self.assertEqual(credited_wickets("retired out", kind), 1)
        for kind in ("run out", "retired hurt", "retired out", "timed out",
                     "obstructing the field", "handled the ball", "hit the ball twice", None):
            self.assertEqual(credited_wickets(kind, None), 0)

    def test_offline_end_to_end(self):
        import duckdb
        from pipelines.cricsheet.builder import EVENT_ARCHIVES, rebuild
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".audit-") as d:
            source = Path(d)
            output = source / "candidate"
            output.mkdir()
            (source / "legacy_players.csv").write_text(
                "Player,Batting Hand,Bowling Type\nTaylor,Left,\nSam,,\nAlex,,\n")
            (source / "player_style_overrides.csv").write_text(
                "cricsheet_id,source,batting_code,bowling_code\n"
                "a0000001,fixture,,RAOS\n")
            (source / "player_profiles.csv").write_text(
                "player_id,full_name,birth_date,cricinfo_id,playing_role\n"
                "a0000001,Alex,2001-01-01,123,Bowler\n")
            for name in EVENT_ARCHIVES:
                with ZipFile(source / name, "w"):
                    pass
            with ZipFile(source / "all_male.zip", "w") as z:
                z.writestr("1.yaml", """info:
  dates: [2024-04-01]
  teams: [Alpha, Beta]
  match_type: T20
  balls_per_over: 6
  players:
    Alpha: [Taylor, Sam]
    Beta: [Alex]
  registry:
    people: {Taylor: 00123456, Sam: b0000002, Alex: a0000001}
innings:
- first:
    team: Alpha
    deliveries:
    - 0.1:
        actual_delivery: 0.1
        batsman: Taylor
        non_striker: Sam
        bowler: Alex
        runs: {batsman: 0, extras: 1, total: 1}
        extras: {wides: 1}
        wicket: {kind: run out, player_out: Sam}
    - 0.2:
        actual_delivery: 0.1
        batsman: Taylor
        non_striker: Sam
        bowler: Alex
        runs: {batsman: 0, extras: 1, total: 1}
        extras: {wides: 1}
        wicket: [{kind: retired out, player_out: Sam}, {kind: stumped, player_out: Taylor}]
    - 0.3:
        actual_delivery: 0.1
        batsman: Taylor
        non_striker: Sam
        bowler: Alex
        runs: {batsman: 4, extras: 0, total: 4}
    - 0.4:
        actual_delivery: 0.2
        batsman: Taylor
        non_striker: Sam
        bowler: Alex
        runs: {batsman: 4, extras: 1, total: 5}
        extras: {noballs: 1}
    - 0.5:
        actual_delivery: 0.2
        batsman: Taylor
        non_striker: Sam
        bowler: Alex
        runs: {batsman: 0, extras: 2, total: 2}
        extras: {byes: 2}
    - 0.6:
        actual_delivery: 0.3
        batsman: Taylor
        non_striker: Sam
        bowler: Alex
        runs: {batsman: 0, extras: 6, total: 6}
        extras: {legbyes: 1, penalty: 5}
""")
            rebuild(source, output, 1)
            with duckdb.connect(str(output / "cricsheet.duckdb"), read_only=True) as db:
                rows = db.execute("""
                    select delivery_number, striker_id, legal_delivery, total_runs,
                           bowler_bowling_type, non_striker_batting_hand
                    from deliveries order by delivery_number limit 3
                """).fetchall()
                self.assertEqual(rows, [
                    (1, "00123456", 0, 1, "Right Arm Off Spin", None),
                    (2, "00123456", 0, 1, "Right Arm Off Spin", None),
                    (3, "00123456", 1, 4, "Right Arm Off Spin", None)])
                from pipelines.cricsheet.audit import check_bowling
                check_bowling(db)
                self.assertEqual(db.execute("""
                    SELECT is_wicket, bowler_wickets_so_far
                    FROM deliveries ORDER BY delivery_number LIMIT 3
                """).fetchall(), [(1, 0), (1, 0), (0, 1)])
                self.assertEqual(db.execute("""
                    SELECT bowler_runs_conceded, bowler_wickets, bowler_runs_conceded_so_far
                    FROM deliveries ORDER BY delivery_number
                """).fetchall(), [(1, 0, 0), (1, 1, 1), (4, 0, 2),
                                (5, 0, 6), (0, 0, 11), (0, 0, 11)])
