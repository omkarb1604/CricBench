"""Extract published sale and team tables. Leave ambiguous player IDs for review."""
import json
import re
import unicodedata
from decimal import Decimal


def urls(year):
    return {"ipl-sold.html":f"https://www.iplt20.com/auction/{year}/sold",
            "teams.html":f"https://www.cricbuzz.com/cricket-series/ipl-{year}/auction/teams"}


def records(page, field):
    text=page.decode().replace(chr(92)+'"','"')
    for match in re.finditer('"'+field+r'"\s*:\s*',text):
        try:
            rows=json.JSONDecoder().raw_decode(text[match.end():])[0]
        except ValueError:
            continue
        if isinstance(rows,list) and rows:
            return rows
    raise ValueError(f"Missing published {field}")


def key(name):
    return re.sub('[^a-z0-9]','',unicodedata.normalize("NFKD",name).lower())


def derive(year,data,players,crore):
    paths=urls(year)
    sales,budgets,teams,limits=[],[],[],[]
    url=paths["ipl-sold.html"]
    for r in records(data["ipl-sold.html"],"soldPlayers"):
        team=r["soldTeam"]["shortName"]
        price=Decimal(str(r["winningBid"]))
        matches=[p for p in players.values() if p[5] in ("sold","rtm") and p[8]==team
                 and price==p[10] and key(p[2])==key(r["displayName"])]
        pid=None
        if len(matches)==1:
            pid=matches[0][1]
            matches[0][18]=url
        sales.append([year,r["id"],pid,r["displayName"],team,r.get("nationality"),
                      r["role"],r.get("capped"),r.get("basePrice"),price,r.get("rtmUsed"),url])
    for t in records(data["ipl-sold.html"],"teams"):
        budgets.append([year,t["shortName"],t["purseTotal"],t["purseSpent"],
                        t["retainedSpent"],t["purseRemaining"],url])
    for t in records(data["teams.html"],"auctionTeamsList"):
        if t["season"]!=f"ipl-{year}":
            raise ValueError("Unexpected team season")
        amounts={k:t[k] for k in ("totalPurse","purseAtStart","purseRemaining","retentionSpent","auctionSpend")}
        teams.append([year,t["teamId"],t["teamName"],t["teamFullName"],
                      *map(crore,amounts.values()),json.dumps(amounts),paths["teams.html"],None])
        limits.append([year,t["teamId"],t["maxPlayers"],t["maxOverseasPlayers"],
                       t["playerSlotsOverseas"],t["playersBought"]])
    return dict(official_sales=sales,official_team_purses=budgets,team_purses=teams,squad_limits=limits)
