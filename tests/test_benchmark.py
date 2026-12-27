import importlib.util
import json
import unittest
from collections import Counter

from benchmark.__main__ import CASES, LOCK, STAMP, prompts, same, score, unique


class Benchmark(unittest.TestCase):
    def test_coverage_and_key_separation(self):
        package=prompts()
        self.assertEqual(len({q["question"] for q in CASES}),100)
        self.assertEqual([c["id"] for c in CASES],[f"Q{i:03}" for i in range(1,101)])
        self.assertEqual(Counter(c["kind"] for c in CASES),
                         {"data":27,"calculation":53,"judgement":20})
        saved=json.loads(LOCK.read_text())
        self.assertEqual({key: saved[key] for key in STAMP}, STAMP)
        self.assertEqual(set(saved["answers"]),{q["id"] for q in CASES})
        for q,case in zip(package["questions"],CASES):
            self.assertEqual(q.keys()-{"id","provider","question","options"},set())
            if "options" in q:
                self.assertIn(case["answer"],q["options"])
                self.assertTrue(case["reason"] and case["evidence"])

    def test_partial_and_incorrect(self):
        expected={c["id"]:5 for c in CASES}
        sub=dict(**STAMP,answers={"Q001":5,"Q002":4,"Q003":True})
        result=score(sub,expected)
        self.assertEqual(result["correct"],1)
        self.assertEqual(result["incorrect"],["Q002","Q003"])
        self.assertEqual(len(result["missing"]),97)
        self.assertEqual(result["by_kind"]["data"]["correct"],1)
        self.assertFalse(same([2,1],[1,2]))
        self.assertFalse(same(3.00001,3))
        self.assertTrue(same(3.1235,3.123456))
        self.assertFalse(same(float("nan"),3.0))

    def test_mismatched_inputs(self):
        with self.assertRaises(ValueError):
            score(dict(**STAMP,answers={"Q101":0}),{})
        for key in STAMP:
            with self.assertRaises(ValueError):
                score({**STAMP,key:"wrong","answers":{}},{})
        with self.assertRaises(ValueError):
            json.loads('{"Q001":1,"Q001":2}',object_pairs_hook=unique)


@unittest.skipUnless(importlib.util.find_spec("duckdb"),"Requires DuckDB")
class BowlingFamilies(unittest.TestCase):
    def test_alias_consensus_and_competition_scope(self):
        import duckdb
        from semantic_layer import install
        with duckdb.connect() as db:
            db.execute("""
              create table player_identities as select * from (values
                 ('21d4e29b','NA Saini','Right Arm Fast Medium'),
                 ('21d4e29b','Navdeep Saini',null),
                 ('other','NA Saini','Left Arm Orthodox'),
                 ('other','X','Right Arm Fast Medium')
              ) a(player_id,player,bowling_type);
              create table deliveries as
              select row_number() over () as delivery_number, * from (values
                 ('IPL','21d4e29b',null),('IPL','other',null),
                 ('IPL','26989d80',null),('PSL','26989d80',null),
                 ('IPL','85ec8e33',null),('IPL','26989d80','Right Arm Off Spin')
              ) b(competition,bowler_id,bowler_bowling_type)
              cross join (select 'T20' match_type,1 innings,0 legal_balls_so_far,
                 120 legal_balls_remaining,0 "over",0 match_overs_reduced,0 match_id,
                 '' batting_team,'' striker,'' non_striker,'' striker_id,'' non_striker_id,
                 null::varchar wicket_type,null::varchar other_wicket_type,
                 null::varchar player_dismissed,null::varchar other_player_dismissed,
                 0 runs_off_bat,1 ball_faced,0 is_boundary,1 legal_delivery,
                 0 bowler_runs_conceded,0 bowler_wickets,1 dot_ball)
            """)
            install(db)
            self.assertEqual(db.sql("select bowling_group from regulation_balls order by delivery_number").fetchall(),
                             [(x,) for x in ("pace","unknown","pace","unknown","spin","spin")])
            self.assertEqual(dict(db.sql("select player_id,style from ipl_families").fetchall()), {
                "21d4e29b":"Right Arm Medium Fast", "26989d80":"Right Arm Medium",
                "85ec8e33":"Right Arm Off Spin", "752f7486":"Right Arm Leg Spin",
                "d2c2b2d5":"Right Arm Off Spin"})
            self.assertEqual(db.sql("select analysis_bowling_type from regulation_balls order by delivery_number").fetchall(),
                             [(x,) for x in ("Right Arm Medium Fast",None,"Right Arm Medium",None,"Right Arm Off Spin","Right Arm Off Spin")])
            self.assertEqual(db.sql("select countif(recorded_bowling_group='unknown') from all_balls").fetchone(),(5,))
