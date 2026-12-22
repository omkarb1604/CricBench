"""Stage a bounded annual Cricbuzz export for review. Never alter auction results."""
import hashlib
import json
import tempfile
import time
from pathlib import Path

from pipelines.ingest import ROOT

BASE = "https://www.cricbuzz.com/api/cricket-auction/"


def get(url):
    import requests
    response = requests.get(url,timeout=30,allow_redirects=False)
    if response.status_code != 200:
        raise RuntimeError(f"{url} HTTP {response.status_code}")
    return response.content


def collect(year, pages, teams=(), players=(), fetch=False, request=get, pause=time.sleep, details=False, evidence=False):
    if not 2008 <= year <= 2100 or not 1 <= pages <= 100 or any(i<=0 for i in (*teams,*players)):
        raise ValueError("Check season, pages and IDs")
    plan = {f"completedNew-{i}":f"completed/{i}/INR/0/0/0/0/0/apl.status_updated_at/DESC/ipl/{year}"
            for i in range(1,pages+1)}
    plan.update({f"b{i}":f"team-bids/{i}/INR/ipl/{year}" for i in teams})
    plan.update({f"p{i}":f"player/{i}/INR/ipl/{year}" for i in players})
    if details and not fetch:
        print("Also one bid-history request for each sold/RTM player, up to 20 per page")
    from .evidence import urls
    pages_to_fetch=urls(year) if evidence else {}
    if not fetch:
        for url in pages_to_fetch.values():
            print(url)
        print("Planned requests",len(plan)+len(pages_to_fetch),*plan.values(),sep="\n")
        return
    folder = Path(tempfile.mkdtemp(prefix=f"auction-{year}-",dir=ROOT/"data"))
    report = {"season":year,"files":{},"complete":False}
    seen = set()
    try:
        queue=list(plan.items())
        for name,route in queue:
            if report["files"]:
                pause(2)
            raw = request(BASE+route)
            obj = json.loads(raw)
            if name.startswith("completed"):
                rows = obj["auctionPlayersList"]
                if rows==[] and seen:
                    continue
                if not isinstance(rows,list) or not rows or len(rows)>20:
                    raise ValueError("No results. Check page range.")
                for row in rows:
                    pid = int(row["playerId"])
                    if pid in seen or row["season"]!=f"ipl-{year}" or not row["auctionStatus"]:
                        raise ValueError("Duplicate player or unexpected auction result")
                    seen.add(pid)
                    if details and row["auctionStatus"] in ("sold","rtm") and pid not in players:
                        queue.append((f"p{pid}",f"player/{pid}/INR/ipl/{year}"))
            else:
                team = name.startswith("b")
                if (obj["season"]!=f"ipl-{year}" or
                        str(obj["teamId" if team else "playerId"])!=name[1:] or
                        not isinstance(obj.get("playersBidOn" if team else "bids"),list)):
                    raise ValueError("Unexpected team or player bid response")
            file = f"{year}-{name}.json"
            (folder/file).write_bytes(raw)
            report["files"][file] = dict(url=BASE+route,sha256=hashlib.sha256(raw).hexdigest())
        for file,url in pages_to_fetch.items():
            pause(2)
            raw=request(url)
            (folder/file).write_bytes(raw)
            report["files"][file]=dict(url=url,sha256=hashlib.sha256(raw).hexdigest())
        report["complete"] = True
    finally:
        report["players"] = len(seen)
        (folder/"manifest.json").write_text(json.dumps(report,indent=2))
        print("Review only",folder)
    return folder
