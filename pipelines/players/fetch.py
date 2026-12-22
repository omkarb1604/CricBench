"""Explicit, resumable ESPN collection from an approved local register snapshot."""
import csv
import json
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from pipelines.ingest import ROOT

URL = "https://site.web.api.espn.com/apis/common/v3/sports/cricket/8048/athletes/"
LOCAL = threading.local()
STOP = threading.Event()


def fetch(key):
    import requests
    if STOP.is_set():
        return None
    if not hasattr(LOCAL, "session"):
        LOCAL.session = requests.Session()
    data = {"id": key, "observed": datetime.now(timezone.utc).isoformat()}
    try:
        r = LOCAL.session.get(URL + key, timeout=12, allow_redirects=False)
        if r.status_code in (403, 429):
            STOP.set()
        if r.status_code != 200:
            return dict(data, error=str(r.status_code))
        a = r.json()["athlete"]
        if str(a["id"]) != key:
            return dict(data, error="ID mismatch")
        data.update({k: a.get(k) for k in ("fullName", "displayName", "displayDOB",
                                           "batStyle", "bowlStyle", "position")})
        team = a.get("team") or {}
        data["team"] = team.get("displayName")
        data["abbreviation"] = team.get("abbreviation")
        data["flag"] = (a.get("flag") or {}).get("alt")
        return data
    except (requests.RequestException, ValueError, KeyError, TypeError) as e:
        return dict(data, error=type(e).__name__)


def collect(folder):
    STOP.clear()
    with (folder / "lineups.csv").open() as f:
        ids = {r["player_id"] for r in csv.DictReader(f)}
    with (folder / "register.csv").open() as f:
        rows = list(csv.DictReader(f))
    counts = Counter(r["key_cricinfo"] for r in rows)
    keys = sorted({r["key_cricinfo"] for r in rows if r["identifier"] in ids
                   and r["key_cricinfo"].isdigit() and counts[r["key_cricinfo"]] == 1})
    dest = folder / "espn.jsonl"
    done = set()
    attempts = Counter()
    if dest.exists():
        with dest.open() as f:
            for line in f:
                row = json.loads(line)
                attempts[row["id"]] += 1
                if not row.get("error") or row.get("error") == "404":
                    done.add(row["id"])
    keys = [k for k in keys if k not in done and attempts[k] < 2]
    print(len(keys), "remaining", flush=True)
    results = Counter()
    with dest.open("a", encoding="utf8") as out, ThreadPoolExecutor(max_workers=4) as pool:
        for start in range(0, len(keys), 100):
            for row in pool.map(fetch, keys[start:start+100]):
                if row:
                    results[row.get("error", "ok")] += 1
                    out.write(json.dumps(row) + "\n")
            out.flush()
            print(start, results, flush=True)
            if STOP.is_set() or (start == 0 and not results["ok"] and not done):
                break


if __name__ == "__main__":
    collect(ROOT / "data/player_inputs")
