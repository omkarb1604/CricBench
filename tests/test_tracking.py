import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pipelines.ingest import ROOT
from pipelines.tracking.codes import coordinates, derive, speed


class Codes(unittest.TestCase):
    def test_layouts(self):
        self.assertEqual(coordinates("17,7,29,16,43,18")[1],(17,7,29,16,43,18))
        self.assertEqual(coordinates("17,7,29,16")[1],(17,7,29,16,None,None))
        for raw in (",29,15,20,21",",10,15","17,,6,7,10,2","1,2"):
            self.assertEqual(coordinates(raw)[1],(None,)*6)
        self.assertEqual(coordinates("")[0],"missing")

    def test_speed(self):
        self.assertEqual(speed("141.0kph"), (141,"kph"))
        for raw in ("inf","nan","10mph","0kph","-5",""):
            self.assertIsNone(speed(raw)[0])

    def test_compound_extras(self):
        for value in ("nb+lb","nb+b","W+nb"):
            self.assertEqual(derive({"Detail":value})[2:6],(False,True,True,False))
        self.assertEqual(derive({"Detail":"W+wd"})[2:6],(True,False,False,False))


@unittest.skipUnless(importlib.util.find_spec("duckdb"), "DuckDB required")
class Target(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT,prefix=".audit-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.key = "inen03052026268128"
        self.url = "https://scores.example/cricket/ind-vs-eng-scorecard-"+self.key
        self.feed_base = "https://feeds.example/cricket/"
        config = self.tmp / "tracking_source.json"
        config.write_text(json.dumps({
            "scorecard_hosts": ["scores.example"],
            "commentary_base_url": self.feed_base,
        }))
        config_patch = patch("pipelines.tracking.target.SOURCE_CONFIG", config)
        config_patch.start()
        self.addCleanup(config_patch.stop)
        self.payload = {"Commentary":[{"Isball":False},{"Isball":True,"Id":1,"Detail":"wd"},
                                     {"Isball":True,"Id":2,"Detail":"","Ball_Line_Length":",29,15,20,21"}]}

    def test_cached_innings_and_failure(self):
        from pipelines.tracking.target import retrieve
        get = Mock(side_effect=[self.payload,RuntimeError("offline")])
        pause = Mock()
        with self.assertRaises(RuntimeError):
            retrieve(self.key,self.tmp,get=get,pause=pause)
        self.assertEqual(pause.call_count,2)
        get.assert_called_with(f"{self.feed_base}{self.key}_commentary_all_2.json")
        get = Mock(return_value=self.payload)
        self.assertEqual(len(retrieve(self.key,self.tmp,get=get,pause=pause)),4)
        self.assertEqual(get.call_count,1)
        retrieve(self.key,self.tmp,get=get,pause=pause)
        self.assertEqual(get.call_count,1)

    def test_input_rejection(self):
        from pipelines.tracking.target import parse,scorecard_id
        for payload in ({},{"Commentary":[]},{"Commentary":self.payload["Commentary"]*2}):
            with self.assertRaises(ValueError):
                parse(payload,1)
        with self.assertRaises(ValueError):
            scorecard_id("https://elsewhere.invalid/"+self.key)

    def test_targeted_merge(self):
        import duckdb
        from pipelines.tracking.provider import Tracking, build
        from pipelines.tracking.target import Additional, requested, parse
        source = self.tmp/"source"
        source.mkdir()
        dest = self.tmp/"dest"
        dest.mkdir()
        retained = self.tmp/"retained"
        retained.mkdir()
        output = self.tmp/"out"
        output.mkdir()
        urls = requested([self.url,self.url],source)
        self.assertEqual(len(urls),1)
        with patch("pipelines.tracking.target.retrieve",
                   return_value=sum([parse(self.payload,n) for n in range(1,5)],[])):
            labels = Additional(source,"t20i-2026",urls,4).acquire(dest)
        raw = f"t20i-2026/raw/{self.key}.csv"
        links = "t20i-2026/links.csv"
        self.assertEqual(labels, {raw: self.url, links: f"tracking/{links}"})
        self.assertFalse(requested([self.url],dest))
        self.assertEqual(Tracking(dest).acquire(retained),
                         {raw: f"tracking/{raw}", links: f"tracking/{links}"})
        build(retained,output)
        with duckdb.connect(str(output/"tracking.duckdb"),read_only=True) as db:
            self.assertEqual(db.execute("select match_id,match_url from fixtures").fetchone(),(self.key,self.url))
            self.assertEqual(db.execute("select deliveries,innings_seen,shots from match_coverage").fetchone(),(8,4,0))
            self.assertEqual(db.execute("select count(*) from partial_coordinates where possible_p5=20").fetchone(),(4,))
            self.assertEqual(db.execute("select release_side(10,'Right'),release_side(10,'Left'),release_side(10,NULL)").fetchone(),
                             ("Over the wicket","Around the wicket",None))
