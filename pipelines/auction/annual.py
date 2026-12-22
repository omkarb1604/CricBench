"""Apply reviewed IPL season packs to a fresh copy of the audited baseline."""
import csv
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import shutil

import duckdb
from . import ARCHIVE, Auction, DB, fingerprint
from .download import BASE
from . import evidence

# CSV columns use the existing provider schema. The tracker supplies player results.
SUPPORT = ("auction_seasons","official_sales","official_shortlists","official_team_purses",
           "team_purses","squad_limits","style_inputs","auction_calls")


def crore(text):
    if text in (None,"","--"):
        return None
    match=re.fullmatch(r"₹([0-9]+(?:[.][0-9]+)?)\s*(Cr|L)",text.strip())
    if not match:
        raise ValueError(f"Unrecognised price {text}")
    return Decimal(match[1])/(100 if match[2]=="L" else 1)


def read_pack(folder):
    manifest=json.loads((folder/"manifest.json").read_text())
    year=manifest["season"]
    if not manifest["complete"] or not isinstance(year,int) or not 2008<=year<=2100:
        raise ValueError("Incomplete auction download")
    data={}
    for file,meta in manifest["files"].items():
        if file not in evidence.urls(year) and not re.fullmatch(fr"{year}-(?:completedNew-|p|b)[0-9]+[.]json",file):
            raise ValueError("Unexpected auction file")
        raw=(folder/file).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=meta["sha256"]:
            raise ValueError("Changed auction input")
        if file in evidence.urls(year):
            data[file]=raw
        else:
            data[file.split("-",1)[1][:-5]]=json.loads(raw)
    return year,data


def results(year,data):
    rows={}
    for name,page in data.items():
        if not name.startswith("completedNew-"):
            continue
        for r in page["auctionPlayersList"]:
            pid=int(r["playerId"])
            status=r["auctionStatus"]
            if r["season"]!=f"ipl-{year}" or pid in rows or status not in ("sold","rtm","unsold","retained","traded"):
                raise ValueError("Unexpected season, duplicate or unknown result")
            src=f"https://www.cricbuzz.com/cricket-series/ipl-{year}/auction/players/{pid}"
            rows[pid]=[year,pid,r["playerName"],r.get("country"),r.get("role"),status,status,
                       r.get("playsFor") or None,r.get("playsForTeam") or None,crore(r.get("basePrice")),
                       crore(r.get("auctionPrice")),r.get("auctionPrice"),r.get("cappedStatus"),
                       r.get("cappedStatus"),src,None,0,src,None,None]
    if not rows:
        raise ValueError("No completed results")
    return rows


def prepare(db,folder):
    year,data=read_pack(folder)
    players=results(year,data)
    derived=evidence.derive(year,data,players,crore) if "ipl-sold.html" in data else {}
    for name in (*SUPPORT,"auction_players"):
        path=folder/(name+".csv")
        if path.exists():
            continue
        with path.open("x",newline="") as stream:
            writer=csv.writer(stream)
            cols=db.table(name).columns
            writer.writerow(cols[:20] if name=="auction_players" else cols)
            if name=="auction_players":
                writer.writerows(players.values())
            elif name in derived:
                writer.writerows(derived[name])
    print("Complete reviewed evidence in",folder)


def insert(db,table,rows):
    if rows:
        db.executemany(f"insert into {table} values ("+",".join("?" for _ in rows[0])+")",rows)


def apply(db,folder):
    year,data=read_pack(folder)
    if year!=db.execute("select max(season)+1 from auction_seasons").fetchone()[0]:
        raise ValueError("Expected next IPL season")
    expected=results(year,data)
    for name in (*SUPPORT,"auction_players"):
        cols=db.table(name).columns
        with (folder/(name+".csv")).open(newline="",encoding="utf-8-sig") as stream:
            header,*rows=csv.reader(stream)
        if header!=(cols[:20] if name=="auction_players" else cols) or not rows:
            raise ValueError("Missing or incompatible evidence for "+name)
        if any(len(row)!=len(header) or row[0]!=str(year) for row in rows):
            raise ValueError("Wrong season or malformed "+name)
        if name=="auction_players":
            cycle=db.execute("select * from auction_seasons where season=?",[year]).fetchall()
            if len(cycle)!=1:
                raise ValueError("Missing cycle")
            for row in rows:
                pid=int(row[1])
                raw=expected.pop(pid,None)
                if raw:
                    if (row[5]!=raw[5] or (row[7] or None)!=(str(raw[7]) if raw[7] else None)
                            or (Decimal(row[10]) if row[10] else None)!=raw[10]):
                        raise ValueError(f"Tracker result mismatch for {pid}")
                elif row[5] not in ("no_recorded_result","retired_before_auction") or not row[17]:
                    raise ValueError("Unsupported non-tracker row")
                row[16]=0
                row.extend(cycle[0][1:])
            if expected:
                raise ValueError("Missing tracker records")
        insert(db,name,[[None if v=="" else v for v in row] for row in rows])
    teams=dict(db.execute("select team_id,team from team_purses where season=?",[year]).fetchall())
    summaries=[]
    for tid,team in teams.items():
        team_data=data[f"b{tid}"]
        if str(team_data["teamId"])!=str(tid) or team_data["season"]!=f"ipl-{year}":
            raise ValueError("Team identity mismatch")
        for r in team_data["playersBidOn"]:
            summaries.append((year,tid,r["playerId"],team,crore(r["latestBid"]),r["totalBids"],
                              r["status"],BASE+f"team-bids/{tid}/INR/ipl/{year}"))
    insert(db,"team_bid_summaries",summaries)
    bids=[]
    for pid,src in db.execute("select cricbuzz_player_id,source_url from auction_players where season=? and status in ('sold','rtm')",[year]).fetchall():
        profile=data[f"p{pid}"]
        if int(profile["playerId"])!=pid or profile["season"]!=f"ipl-{year}":
            raise ValueError("Bid identity mismatch")
        for seq,b in enumerate(reversed(profile["bids"]),1):
            bids.append((year,pid,seq,b["bidTeamId"],b["bidTeamName"],crore(b["bidPrice"]),
                         b["bidPrice"],b.get("status"),src))
    insert(db,"bids",bids)
    db.execute(f"""
        update auction_players a set published_bid_rows=(select count(*) from bids b
            where b.season=a.season and b.cricbuzz_player_id=a.cricbuzz_player_id) where season={year};
        insert into unsold_results select season,cricbuzz_player_id,player,status,source_url
            from auction_players where season={year} and status='unsold';
        insert into call_inputs select season,report_group,player,phase,call_outcome,order_evidence,order_source
            from auction_calls where season={year};
        insert into auction_bowling_styles select s.season,s.list_no,s.listed_name,s.specialism,
            i.printed_style,i.bowling_family,a.cricbuzz_player_id,s.source_url
            from style_inputs i join official_shortlists s using(season,list_no)
            left join auction_players a on a.season=s.season and a.official_list_no=s.list_no
            where s.season={year};
    """)
    db.execute(f"""update auction_players a set verification_url=o.source_url
        from official_sales o where a.season={year} and o.season=a.season
        and a.cricbuzz_player_id=o.cricbuzz_player_id""")
    date=(folder/"auction-date.txt").read_text().strip()
    db.execute("insert into auction_dates values (?,?::date)",[year,date])
    validate_year(db,year)


def validate_year(db,year):
    def check(sql):
        if db.execute(sql.replace("@year",str(year))).fetchone():
            raise ValueError("Auction reconciliation failed: "+sql[:130])
    check("""select 1 where not exists (select 1 from official_sales where season=@year)""")
    check("""select * from auction_players where season=@year and (source_url is null or
          (status in ('sold','rtm') and (team_id is null or final_crore is null or final_crore<=0)))""")
    check("""select * from official_sales where season=@year and
          (ipl_player_id is null or source_url is null or cricbuzz_player_id is null)""")
    check("""select * from squad_limits where season=@year and
          (final_squad>max_squad or final_overseas>max_overseas or final_squad<final_overseas)""")
    check("""select * from auction_calls where season=@year and
          (call_outcome not in ('sold','passed') or (call_outcome='sold' and overseas_purchase is null))""")
    check("""select cricbuzz_player_id from auction_players where season=@year
             group by 1 having count(*)<>1 or cricbuzz_player_id is null""")
    check("""select report_group from auction_calls where season=@year group by 1 having count(*)<>1""")
    check("""select * from auction_calls c left join auction_players p using(season,cricbuzz_player_id)
             where season=@year and (p.player is null or c.order_source is null or c.order_evidence is null)""")
    sales="select cricbuzz_player_id,team,final_crore from auction_players where season=@year and status in ('sold','rtm')"
    side="select cricbuzz_player_id,team_id,count(*),max(bid_crore) from bids where season=@year group by all"
    def equal(a,b):
        check(f"({a} except all {b}) union all ({b} except all {a})")
    equal("select team_id from team_purses where season=@year",
          "select team_id from squad_limits where season=@year")
    equal(sales,"select cricbuzz_player_id,team,winning_crore from official_sales where season=@year")
    equal(sales,"""select cricbuzz_player_id,team,price_crore from auction_calls join team_purses
          on auction_calls.season=team_purses.season and buyer_id=team_id
          where auction_calls.season=@year and call_outcome='sold'""")
    equal(side,"select cricbuzz_player_id,team_id,bid_count,last_bid_crore from team_bid_summaries where season=@year")
    equal(sales,"""select cricbuzz_player_id,team,bid_crore from bids where season=@year
          qualify row_number() over(partition by cricbuzz_player_id order by bid_sequence desc)=1""")
    equal("select team,remaining_crore,total_purse_crore from team_purses where season=@year",
          "select team,remaining_crore,total_crore from official_team_purses where season=@year")
    equal("select team_id,final_squad from squad_limits where season=@year",
          "select team_id,count(*) from auction_day_roster_ledger where season=@year group by team_id")
    check("""select * from team_purses t where season=@year and (remaining_crore is null or
          remaining_crore<0 or auction_opening_crore-remaining_crore is distinct from
          (select coalesce(sum(final_crore),0) from auction_players a where a.season=t.season
           and a.team_id=t.team_id and status in ('sold','rtm')))""")
    check("""select * from auction_room where season=@year and
          (purse_before_crore<0 or slots_before<0 or overseas_slots_before<0)""")
    check("""select * from auction_players a where season=@year and status='unsold' and not exists
          (select 1 from auction_calls c where c.season=a.season and c.cricbuzz_player_id=a.cricbuzz_player_id)""")


def roster(db):
    db.execute("""
        create table auction_dates(season int primary key, auction_date date not null);
        insert into auction_dates values(2026,'2025-12-16'),(2027,'2026-12-16');
        create or replace view auction_day_roster_ledger as
        select a.season,d.auction_date as as_of_date,0 as report_group,'opening roster' as entry_type,
               a.cricbuzz_player_id,a.player,a.team_id,a.team,a.status as acquisition_type,
               a.final_crore as listed_price_crore,null::decimal(16,7) as auction_purse_debit_crore,a.source_url
        from auction_players a join auction_dates d using(season) where status in ('retained','traded')
        union all
        select a.season,d.auction_date,c.report_group,'auction purchase',a.cricbuzz_player_id,
               a.player,c.buyer_id,a.team,a.status,c.price_crore,c.price_crore,c.order_source
        from auction_calls c join auction_players a using(season,cricbuzz_player_id)
        join auction_dates d using(season) where c.call_outcome='sold'
    """)


class Annual(Auction):
    revision = Auction.revision+"-"+hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

    def __init__(self, raw, addition=None):
        super().__init__(raw/ARCHIVE)
        self.raw,self.addition=raw,addition

    def acquire(self,folder):
        labels=super().acquire(folder)
        packs=sorted(self.raw.glob("season-*"))
        if self.addition:
            packs.append(self.addition)
        for pack in packs:
            year,_=read_pack(pack)
            target=folder/f"season-{year}"
            target.mkdir()
            files=[t+".csv" for t in (*SUPPORT,"auction_players")]
            files.extend(["auction-date.txt","manifest.json"])
            files.extend(json.loads((pack/"manifest.json").read_text())["files"])
            for name in files:
                shutil.copyfile(pack/name,target/name)
                labels[f"{target.name}/{name}"]=f"IPL {year} reviewed auction inputs"
        return labels

    def build(self,inputs,output):
        super().build(inputs,output)
        Auction.validate(output)
        with duckdb.connect(str(output/DB)) as db:
            roster(db)
            for folder in sorted(inputs.glob("season-*")):
                apply(db,folder)

    @staticmethod
    def validate(output):
        with duckdb.connect(str(output/DB),read_only=True) as db:
            years=[y for y, in db.execute("select season from auction_dates where season>2027 order by season").fetchall()]
            if not years:
                raise ValueError("No additional seasons")
            for year in years:
                validate_year(db,year)
            return dict(annual=years,player_seasons=db.table("auction_players").shape[0],
                        bids=db.table("bids").shape[0],sales=db.sql("from auction_players where status in ('sold','rtm')").shape[0],
                        fingerprint=hashlib.sha256(json.dumps(fingerprint(db),sort_keys=True).encode()).hexdigest())
