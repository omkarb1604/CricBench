"""One-time comparison of archived edition exports against single-match raw CSVs."""
from collections import Counter
from pathlib import Path
import json
from .provider import records, SEED

FIELDS = ("Batsman","Bowler","Ball_Line_Length","Shot_type","Ball_Speed","ZAD","Detail",
          "Extras_Runs","Dismissed","Summary.Over","Summary.Runs","Summary.Wickets",
          "Summary.Balls","Summary.Current_runrate","Summary.Required_runrate",
          "Bowler_Details.Overs","Shot_type_id")


def audit(root):
    results = {}
    for folder in sorted(SEED.iterdir()):
        season = folder.name
        if not (folder/"raw").is_dir():
            continue
        raw = {(p.stem,int(r["inning_no"]),int(r["Id"])): r
               for p in (folder/"raw").glob("*.csv") for r in records(p)}
        counts, conflicts = Counter(), Counter()
        unmatched = Counter()
        filename = next((root/season).glob("*FINAL_enriched.csv"))
        for r in records(filename):
            key = r["match_id"],int(r["innings"]),int(r["Id"])
            ref = raw[key]
            counts[key] += 1
            for field in FIELDS:
                v,w = r.get(field,""),ref.get(field,"")
                if v != w:
                    conflicts[field] += 1
                    try:
                        same = float(v) == float(w)
                    except ValueError:
                        same = False
                    if not same:
                        unmatched[field] += 1
        if raw.keys()!=counts.keys():
            raise ValueError(season)
        results[season] = dict(rows=sum(counts.values()),unique=len(counts),copies=max(counts.values()),
                               text_differences=conflicts,after_numeric_comparison=unmatched)
    return results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    print(json.dumps(audit(parser.parse_args().directory),indent=2))
