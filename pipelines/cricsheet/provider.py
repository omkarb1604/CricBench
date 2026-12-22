"""Rebuild and verify the pinned men's Cricsheet release offline."""
import argparse
import json
import shutil
from pathlib import Path

import duckdb
from pipelines.ingest import ROOT, Store, inventory, digest
from .audit import check_snapshot
from .builder import rebuild
from .player_identity import load_style_overrides

BENCHMARK = """
SELECT innings, count(DISTINCT match_id), sum(legal_delivery),
       sum(bowler_runs_conceded), sum(bowler_wickets)
FROM deliveries
WHERE competition='IPL' AND season_year BETWEEN 2022 AND 2026
  AND venue='Wankhede Stadium, Mumbai'
  AND bowler_bowling_type IN ('Right Arm Leg Spin','Left Arm Orthodox',
                              'Right Arm Off Spin','Left Arm Chinaman')
GROUP BY innings ORDER BY innings
"""


class Cricsheet:
    provider = "cricsheet"

    def __init__(self, source, workers=4):
        self.source = Path(source)
        self.workers = workers
        self.spec = json.loads((ROOT / "config/cricsheet.json").read_text())
        self.revision = "bowling-accounting-v2-" + digest(self.spec)

    def acquire(self, folder):
        labels = {}
        for name in self.spec["files"]:
            path = folder / name
            if path.resolve() != path or folder not in path.resolve().parents:
                raise ValueError("Invalid manifest path")
            path.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(self.source / name, path)
            labels[name] = self.spec["release"] + "/" + name
        self.check_inputs(inventory(folder))
        return labels

    def check_inputs(self, files):
        actual = {k: v["sha256"] for k, v in files.items()}
        if actual != self.spec["files"]:
            raise ValueError("Frozen input checksum mismatch")

    def build(self, inputs, output):
        if len(load_style_overrides(inputs / "player_style_overrides.csv")) != 4353:
            raise ValueError("Unexpected override count")
        rebuild(inputs, output, self.workers)

    def validate(self, output):
        with duckdb.connect(str(output / "cricsheet.duckdb"), read_only=True) as db:
            check_snapshot(db)
            rows = {name: db.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
                    for name in self.spec["rows"]}
            if rows != self.spec["rows"]:
                raise ValueError(rows)
            spin = db.execute(BENCHMARK).fetchall()
            if spin != [(1,49,1950,2660,83), (2,49,1918,2750,90)]:
                raise ValueError(spin)
            if db.execute("""SELECT count(*) FROM deliveries WHERE 'nan' IN
                (striker_batting_hand,non_striker_batting_hand,bowler_bowling_type)""").fetchone()[0]:
                raise ValueError("Unnormalised player styles")
        return dict(rows=rows, wankhede=spin, overrides=4353, baseline=self.spec["release"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=range(1, 17), default=4)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    store = Store()
    if (store.releases/"registry.sqlite").exists() and store.history("cricsheet"):
        release=store.current("cricsheet")
        raw=store.folder(release,raw=True)
        if release["revision"].startswith("manual-"):
            from .download import Updated
            adapter=Updated(raw,raw)
        else:
            adapter=Cricsheet(raw,args.workers)
            adapter.check_inputs(release["inputs"])
        checks=adapter.validate(store.folder(release))
        if digest(checks)!=digest(release["checks"]):
            raise ValueError("Stored Cricsheet checks differ")
    elif args.verify:
        raise LookupError("Cricsheet not installed")
    else:
        release=store.ingest(Cricsheet(ROOT/"data/inbox",args.workers))
        checks=release["checks"]
    print(json.dumps(checks, indent=2))
    print(store.folder(release) / "cricsheet.duckdb")
