import csv
import importlib.util
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pipelines.ingest import ROOT
from pipelines.players.profiles import FIELDS, arm, date_of_birth, internal, resolve


class Profiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT, prefix=".audit-")
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name)
        (self.src / "parent.json").write_text('{"register_date":"2026-12-22"}')
        (self.src / "register.csv").write_text(
            "identifier,name,key_cricinfo,key_cricbuzz\n44a5f2b2,Hamza Khan,1093631,123\n"
            "c65e0275,Babar Ali,,\na0000001,Taylor,211,\na0000002,Taylor,212,\n")
        (self.src / "player_style_overrides.csv").write_text(
            "cricsheet_id,batting_code,bowling_code,source\nc65e0275,L,LAO,player-1093631\n")
        records = [
            dict(id="1093631",displayDOB="16/2/1998",displayName="Hamza Khan",
                 team="Rwanda",flag="RWN",abbreviation="RWN",position={"name":"Unknown"}),
            dict(id="211",displayDOB="31/02/2000",team="Franchise",flag="F",abbreviation="F",
                 position={"name":"Bowler"},bowlStyle=[{"description":"Legbreak"}]),
            dict(id="212",error="503")]
        (self.src / "espn.jsonl").write_text("".join(
            json.dumps(dict(x, observed="2026-12-22T00:00:00Z"))+"\n" for x in records))
        self.base = [
            ("44a5f2b2","Hamza Khan",None,date(1998,2,16),None,"1093631",None,None),
            ("c65e0275","Babar Ali",None,date(1977,6,1),None,"1093631","Left","Left Arm Orthodox"),
            ("a0000001","Taylor",None,None,None,None,None,None),
            ("a0000002","Taylor",None,None,None,"212","Left",None)]
        self.rows = resolve(self.src,self.base,{"Rwanda"})

    def test_espn_birth_date_precedence(self):
        self.base[2] = ("a0000001","Taylor",None,date(1999,1,1),None,"211",None,None)
        def resolved():
            rows = resolve(self.src,self.base,{"Rwanda"})
            return next(r for r in rows["facts"] if r[:2] == (internal("a0000001"), "birth_date"))
        self.assertEqual(resolved()[2], "1999-01-01")
        cache = self.src / "espn.jsonl"
        cache.write_text(cache.read_text().replace("31/02/2000","28/02/2000"))
        self.assertEqual(resolved()[2], "2000-02-28")
        self.assertTrue(resolved()[3].endswith("/211"))

    def test_identity(self):
        rows = self.rows["master"]
        self.assertEqual(len({r[0] for r in rows}), 4)
        self.assertEqual(rows[0][2:4], ("1093631","123"))
        self.assertIsNone(rows[1][2])
        self.assertNotEqual(internal("a0000001"), internal("a0000002"))
        self.assertEqual(rows[2][0], internal("a0000001"))

    def test_gaps_and_affiliation(self):
        facts = {(p,k):v for p,k,v,*_ in self.rows["facts"]}
        self.assertEqual(facts[internal("44a5f2b2"),"country"],"Rwanda")
        self.assertNotIn((internal("44a5f2b2"),"playing_role"), facts)
        self.assertNotIn((internal("c65e0275"),"bowling_style"), facts)
        self.assertNotIn((internal("a0000001"),"country"), facts)
        self.assertEqual(facts[internal("a0000001"),"bowling_arm"],"Right")
        self.assertEqual(facts[internal("a0000002"),"batting_hand"],"Left")
        self.assertEqual(len(facts)+len(self.rows["gaps"]), len(FIELDS)*4)

    def test_conflict_is_quarantined(self):
        self.base[0] = (*self.base[0][:3],date(1997,1,1),*self.base[0][4:])
        result = resolve(self.src,self.base,{"Rwanda"})
        self.assertFalse(any(r[2]=="1093631" for r in result["links"]))

    def test_parsing(self):
        self.assertIsNone(date_of_birth({"displayDOB":"31/2/2000"}))
        self.assertEqual(arm("Slow left-arm orthodox"),"Left")
        self.assertIsNone(arm("unknown"))

    def test_priority(self):
        config = json.loads((ROOT/"config/project.json").read_text())["coverage"]
        countries = config["player_type_priority"]["country_group_definition"]
        self.assertEqual(len(set(countries)),15)
        self.assertIn("Nepal",countries)
        aliases = json.loads((ROOT/"config/competition_aliases.json").read_text())
        self.assertTrue(set(config["priority_competitions"]) <= set(aliases.values()))

    @unittest.skipUnless(importlib.util.find_spec("duckdb"), "DuckDB is required")
    def test_age_on(self):
        import duckdb
        sql = (ROOT/"pipelines/players/master.sql").read_text()
        with duckdb.connect() as db:
            db.execute("CREATE MACRO age_on"+sql.split("CREATE MACRO age_on")[1].split(";")[0])
            self.assertEqual(db.execute("""select age_on('2000-12-25','2024-12-24'),
                age_on('2000-12-25','2024-12-25'),age_on(null,'2024-12-25'),
                age_on('2020-01-01','2019-01-01')""").fetchone(), (23,24,None,None))
