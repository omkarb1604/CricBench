"""Coordinated on-demand Cricsheet and Player Master refresh."""
import csv
import json
import shutil
import sqlite3
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from pipelines.ingest import ROOT, Store, inventory
from pipelines.players import fetch, register
from pipelines.players.lineups import extract
from pipelines.players.profiles import arm, styles, csv_rows
from pipelines.players.provider import PlayerMaster
from .download import Updated, compare, download


def style_code(text):
    if text in ("Legbreak","Legbreak googly"):
        return "RALS"
    if text=="Right-arm offbreak":
        return "RAOS"
    if text=="Left-arm wrist-spin":
        return "LAC"
    if text=="Slow left-arm orthodox":
        return "LAO"
    side=arm(text)
    if side and ("medium" in text or "fast" in text):
        return side[0]+"AFM"


def enrich(previous, incoming, inputs, old):
    # Preserve reviewed overrides. Only add styles for unambiguous new IDs.
    people = {r["player_id"]:r["alias"] for r in csv_rows(inputs/"lineups.csv")}
    with duckdb.connect(str(old),read_only=True) as db:
        existing = {x for x, in db.execute("select player_id from player_identities").fetchall()}
    new = people.keys()-existing
    if not new:
        return 0
    rows = list(csv_rows(inputs/"register.csv"))
    counts = Counter(r["key_cricinfo"] for r in rows)
    with (inputs/"espn.jsonl").open() as stream:
        profiles = {r["id"]:r for r in map(json.loads,stream) if not r.get("error")}
    source=previous/"player_style_overrides.csv"
    known={r["cricsheet_id"] for r in csv_rows(source)}
    target=incoming/source.name
    shutil.copyfile(source,target)
    added=0
    with target.open("a",newline="") as stream:
        writer=csv.writer(stream)
        for row in rows:
            pid,key=row["identifier"],row["key_cricinfo"]
            if pid not in new or pid in known or counts[key]!=1 or key=="1093631":
                continue
            profile=profiles.get(key,{})
            hands={arm(s) for s in styles(profile,"batStyle")}
            bowls={style_code(s) for s in styles(profile,"bowlStyle")}
            bat=next(iter(hands)) if len(hands)==1 else None
            bowl=next(iter(bowls)) if len(bowls)==1 else None
            if bat or bowl:
                writer.writerow([pid,people[pid],bat and bat[0],bowl,fetch.URL+key])
                added+=1
    return added


def pair(con):
    return dict(con.execute("select provider,id from active where provider in ('cricsheet','players')"))


def publish(store,stage,before):
    with stage.connection() as src,store.connection(write=True) as dest:
        if pair(dest)!=before:
            raise ValueError("Active data changed while refreshing")
        revisions=pair(src)
        for name,key in revisions.items():
            raw=src.execute("select manifest from releases where id=?",[key]).fetchone()[0]
            dest.execute("insert or ignore into releases values (?,?)",[key,raw])
            manifest=store._read(dest,name,key)
            if name=="players":
                parent=json.loads((store.folder(manifest,raw=True)/"parent.json").read_text())
                if parent["id"]!=revisions["cricsheet"]:
                    raise ValueError("Stale player parent")
            dest.execute("insert or replace into active values (?,?)",[name,key])
    return revisions


def report_changes(store,old,new,folder):
    previous=store.folder(old)/"cricsheet.duckdb"
    current=store.folder(new)/"cricsheet.duckdb"
    with duckdb.connect(str(current),read_only=True) as db:
        dates=db.execute("select max(date) from matches").fetchone()[0]
        removed=0
        if previous!=current:
            db.execute("attach '"+str(previous).replace("'","''")+"' as prior (read_only)")
            if dates<db.execute("select max(date) from prior.matches").fetchone()[0]:
                raise ValueError("Match cutoff went backwards")
            db.execute("""copy (select match_id,innings,delivery_number from prior.deliveries
                anti join deliveries using(match_id,innings,delivery_number) order by all)
                to ? (header,format csv)""",[str(folder/"removed-positions.csv")])
            with (folder/"removed-positions.csv").open() as stream:
                removed=sum(1 for _ in stream)-1
        return dict(through=str(dates),removed_positions=removed,
                    previous_rows=old["checks"]["rows"],current_rows=new["checks"]["rows"])


def update(store,work,log,info):
    stage=Store(store.releases.parent.parent)
    stage.releases=work/"registry"
    stage.releases.mkdir()
    with store.connection() as src,sqlite3.connect(stage.releases/"registry.sqlite") as dest:
        src.backup(dest)
    with stage.connection() as con:
        before=pair(con)
    info["before"]=before
    old=stage.current("cricsheet")
    master=stage.current("players")
    previous=stage.folder(old,raw=True)
    saved=stage.folder(master,raw=True)
    incoming=work/"downloads"
    incoming.mkdir()
    download(incoming)
    info["downloads"]=inventory(incoming)
    delta=compare(previous,incoming)
    info["matches"]=delta
    inputs=work/"inputs"
    inputs.mkdir()
    register.download(inputs)
    info["register"]=inventory(inputs)["register.csv"]
    changed=any(any(group.values()) for group in delta.values())
    if any(delta["all_male.zip"].values()):
        extract(incoming/"all_male.zip",inputs/"lineups.csv")
    else:
        shutil.copyfile(saved/"lineups.csv",inputs/"lineups.csv")
    old_register=saved/"register.csv"
    if not {r["identifier"] for r in csv_rows(old_register)} <= {r["identifier"] for r in csv_rows(inputs/"register.csv")}:
        raise ValueError("Register lost existing identifiers. Review source before replacing.")
    cache=inputs/"espn.jsonl"
    shutil.copyfile(saved/cache.name,cache)
    offset=cache.stat().st_size
    fetch.collect(inputs)
    with cache.open("rb") as stream:
        stream.seek(offset)
        errors=Counter(r.get("error","ok") for r in map(json.loads,stream))
    info["espn"]=dict(errors)
    if fetch.STOP.is_set() or errors.keys()-{"ok","404"}:
        shutil.copyfile(cache,log/"espn-review.jsonl")
        raise ValueError(f"ESPN errors, no activation: {errors}")
    cricket=old
    if changed:
        info["new_style_overrides"]=enrich(previous,incoming,inputs,stage.folder(old)/"cricsheet.duckdb")
        cricket=stage.ingest(Updated(previous,incoming))
    info.update(report_changes(stage,old,cricket,log))
    same_register=old_register.read_bytes()==(inputs/"register.csv").read_bytes()
    parent=json.loads((saved/"parent.json").read_text())
    updated=master
    if changed or not same_register or errors or parent["id"]!=cricket["id"]:
        parent["id"]=cricket["id"]
        if not same_register:
            parent["register_date"]=datetime.now(timezone.utc).date().isoformat()
        (inputs/"parent.json").write_text(json.dumps(parent))
        updated=stage.ingest(PlayerMaster(stage,inputs))
    info["player_checks"]=updated["checks"]
    info["previous_coverage"]=master["checks"]["known"]
    for file in ("missing_fields.csv","competition_coverage.csv","identity_review.csv"):
        shutil.copyfile(stage.folder(updated)/file,log/file)
    info["after"]=publish(store,stage,before)


def summary(info):
    lines=["# Cricsheet refresh — "+info["status"],""]
    if "error" in info:
        lines.append("Refresh stopped. "+info["error"])
    if "current_rows" in info:
        lines += ["Matches through "+info["through"],"", "| Measure | Before | After |",
                  "| --- | ---: | ---: |"]
        for key in ("matches","deliveries","match_events","player_profiles"):
            lines.append(f'| {key} | {info["previous_rows"][key]:,} | {info["current_rows"][key]:,} |')
        lines.append("")
        for name,delta in info["matches"].items():
            lines.append(f'- {name} — {len(delta["added"])} added, {len(delta["revised"])} revised')
        lines.append(f'- Removed delivery positions — {info["removed_positions"]:,}')
        if info["removed_positions"]:
            lines.append("[Inspect removed positions](removed-positions.csv)")
    if "player_checks" in info:
        checks=info["player_checks"]
        lines += ["","| Player field | Previously known | Now known | Missing |","| --- | ---: | ---: | ---: |"]
        for field,count in sorted(checks["known"].items()):
            lines.append(f'| {field} | {info["previous_coverage"].get(field,0):,} | {count:,} | {checks["master"]-count:,} |')
        lines += ["","[Player gaps](missing_fields.csv) · [Coverage](competition_coverage.csv) · [Identity review](identity_review.csv)"]
    return "\n".join(lines)+"\n\n## Audit details\n\n"


def refresh(store=None):
    store=store or Store()
    root=store.releases.parent.parent
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    log=root/"outputs"/("refresh-"+stamp)
    log.mkdir(parents=True)
    info={"started_utc":stamp,"status":"failed"}
    try:
        with tempfile.TemporaryDirectory(dir=root/"data") as work:
            update(store,Path(work),log,info)
        info["status"]="unchanged" if info["after"]==info["before"] else "activated"
    except Exception as exc:
        info["error"]=str(exc)
        raise
    finally:
        report=log/"refresh-changes.md"
        report.write_text(summary(info)+"```json\n"+
                          json.dumps(info,indent=2)+"\n```\n")
        print(report,flush=True)
    return info
