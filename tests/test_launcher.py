import contextlib
import importlib.util
import io
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cricbench
from pipelines.ingest import ROOT, Store


class Launcher(unittest.TestCase):
    def test_fetch_scope(self):
        for args in (["refresh","auction","--fetch"],["refresh","players","--f"],
                     ["refresh","tracking","--inbox"],["refresh","players","--inbox","--fetch"]):
            with patch.object(sys,"argv",["cricbench.py",*args]), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    cricbench.main()
                self.assertEqual(error.exception.code,2)

    def test_player_replay_offline(self):
        from argparse import Namespace
        with patch("pipelines.ingest.Store"),patch("cricbench.run") as run,patch("cricbench.status"):
            cricbench.refresh(Namespace(provider="players",fetch=False,inbox=False))
            run.assert_called_once_with(cricbench.PYTHON,"-B","-m","pipelines.players","--replay")

    @unittest.skipUnless(importlib.util.find_spec("duckdb"),"Requires DuckDB")
    def test_absence_vs_dangling_pointer(self):
        with tempfile.TemporaryDirectory(dir=ROOT,prefix=".audit-") as tmp:
            root=Path(tmp)
            (root/"config").mkdir()
            for name in ("VERSION","config/project.json"):
                shutil.copyfile(ROOT/name,root/name)
            store=Store(root)
            output=io.StringIO()
            with contextlib.redirect_stdout(output):
                cricbench.status(store)
            self.assertEqual(output.getvalue().count("not installed"),4)
            with store.connection(write=True) as con:
                con.execute("insert into active values ('auction','missing')")
            with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError,"integrity"):
                    cricbench.status(store)
