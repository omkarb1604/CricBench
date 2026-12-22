"""Offline acquisition, comparison and failure-path checks."""
import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from zipfile import ZipFile

from pipelines.ingest import ROOT,Store


@unittest.skipUnless(all(importlib.util.find_spec(x) for x in ("duckdb","pandas","yaml")), "Requires analytics packages")
class Manual(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=ROOT,prefix=".audit-")
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        (self.folder/"data").mkdir()

    def test_compare_and_removal(self):
        from pipelines.cricsheet.download import EVENT_ARCHIVES,compare
        a,b=self.folder/"old",self.folder/"new"
        for d in a,b:
            d.mkdir()
            for name in EVENT_ARCHIVES:
                with ZipFile(d/name,"w") as z:
                    z.writestr("11.json","{}")
            with ZipFile(d/"all_male.zip","w") as z:
                z.writestr("11.yaml",d.name)
                if d==b:
                    z.writestr("12.yaml","added")
        self.assertEqual(compare(a,b)["all_male.zip"],{"added":["12"],"revised":["11"]})
        with self.assertRaisesRegex(ValueError,"missing"):
            compare(b,a)

    def test_download_rejects_http_failure(self):
        from pipelines.cricsheet.download import download
        from unittest.mock import MagicMock
        import sys
        requests=MagicMock()
        requests.get.return_value.__enter__.return_value.status_code=503
        with patch.dict(sys.modules,requests=requests):
            with self.assertRaisesRegex(RuntimeError,"503"):
                download(self.folder)
        self.assertFalse((self.folder/"all_male.zip").exists())

    def test_failure_logged(self):
        from pipelines.cricsheet.refresh import refresh
        (self.folder/"config").mkdir()
        for name in ("config/project.json","VERSION"):
            shutil.copyfile(ROOT/name,self.folder/name)
        with patch("pipelines.cricsheet.refresh.update",side_effect=ValueError("bad input")):
            with self.assertRaisesRegex(ValueError,"bad input"):
                refresh(Store(self.folder))
        log=next(self.folder.glob("outputs/*/refresh-changes.md"))
        self.assertIn("bad input",log.read_text())

    def test_refresh_requires_matching_start(self):
        from pipelines.cricsheet.refresh import publish
        (self.folder/"config").mkdir()
        for name in ("config/project.json","VERSION"):
            shutil.copyfile(ROOT/name,self.folder/name)
        store=Store(self.folder)
        with store.connection(write=True) as con:
            con.execute("insert into active values ('cricsheet','concurrent')")
        with self.assertRaisesRegex(ValueError,"changed"):
            publish(store,store,{"cricsheet":"earlier"})

    def test_style_classification(self):
        from pipelines.cricsheet.refresh import style_code
        self.assertEqual(style_code("Left-arm wrist-spin"),"LAC")
        self.assertEqual(style_code("Right-arm fast-medium"),"RAFM")
        self.assertIsNone(style_code("Right-arm bowler"))

    def test_auction_preview_and_scope(self):
        from pipelines.auction.download import collect
        from pipelines.auction.annual import read_pack, crore
        from decimal import Decimal
        request=Mock(side_effect=[json.dumps(row).encode() for row in [
            {"auctionPlayersList":[{"playerId":101,"season":"ipl-2028","auctionStatus":"sold"}]},
            {"teamId":"4","season":"ipl-2028","playersBidOn":[]},
            {"playerId":101,"season":"ipl-2028","bids":[]}]])
        collect(2028,1,[4],request=request)
        request.assert_not_called()
        with patch("pipelines.auction.download.ROOT",self.folder):
            folder=collect(2028,1,[4],fetch=True,request=request,details=True,pause=lambda _:None)
        self.assertEqual(len(read_pack(folder)[1]),3)
        self.assertEqual(crore("₹30 L"),Decimal("0.30"))
        self.assertEqual(crore("₹3.2 Cr"),Decimal("3.2"))
        (folder/"2028-p101.json").write_text("{}")
        with self.assertRaisesRegex(ValueError,"Changed"):
            read_pack(folder)

    def test_wrong_auction_season(self):
        from pipelines.auction.download import collect
        with patch("pipelines.auction.download.ROOT",self.folder):
            with self.assertRaisesRegex(ValueError,"unexpected"):
                collect(2028,1,fetch=True,request=lambda _:b'{"auctionPlayersList":[{"season":"ipl-2027","playerId":1}]}')
        manifest=next(self.folder.glob("data/*/manifest.json"))
        self.assertFalse(json.loads(manifest.read_text())["complete"])
