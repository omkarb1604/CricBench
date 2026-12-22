"""Create a new, allowlisted match database with no enrichment or raw archives."""
import json
from pathlib import Path
from zipfile import ZipFile

import duckdb

from pipelines.ingest import ROOT
from semantic_layer import install
from semantic_layer.verify import verify

NOTICE = """Contains information from Cricsheet (https://cricsheet.org/downloads/)
made available under the ODC Attribution License (ODC-By).
https://opendatacommons.org/licenses/by/1-0/
CricBench transformed the supplied match files into DuckDB tables and derived
scoring fields. Source coverage exclusions are preserved in the attached notices.
Credit Cricsheet and include the licence link in work based on these data.
"""
COLUMNS = json.loads((ROOT/"distribution/match_columns.json").read_text())
NULLS = {
    "deliveries": "null::varchar as bowler_bowling_type, null::varchar as striker_batting_hand, "
                  "null::varchar as non_striker_batting_hand, null::bigint as spin_balls_so_far, "
                  "null::bigint as pace_balls_so_far",
    "player_identities": "null::varchar as batting_hand, null::varchar as bowling_type",
}


def build(store, manifest, raw, out):
    source = store.folder(manifest)/"cricsheet.duckdb"
    archives = sorted(store.folder(manifest,raw=True).glob("*.zip"))
    if len(archives)!=3:
        raise ValueError("Review Cricsheet archive set")
    (raw/"NOTICE.txt").write_text(NOTICE)
    licenses=set()
    for path in archives:
        with ZipFile(path) as archive:
            licenses.add(archive.read("LICENSE.txt"))
            (raw/(path.stem+"-README.txt")).write_bytes(archive.read("README.txt"))
    if len(licenses)!=1 or not next(iter(licenses)).startswith(b"# ODC Attribution License (ODC-By)"):
        raise ValueError("Review source licences")
    (raw/"LICENSE.txt").write_bytes(licenses.pop())
    with duckdb.connect(str(out/"cricsheet.duckdb")) as db:
        db.execute("set threads=3")
        db.execute("set memory_limit='1GB'")
        db.execute("set temp_directory=?", [str(out.parent/"spill")])
        db.execute("attach '"+str(source).replace("'","''")+"' as source (read_only)")
        for table,names in COLUMNS.items():
            cols=",".join('"'+n+'"' for n in names)
            extra=", "+NULLS[table] if table in NULLS else ""
            db.execute(f"create table {table} as select {cols}{extra} from source.{table}")
            for schema in ("source.main","main"):
                result=db.execute(f"""select count(*),bit_xor(hash(t)),sum(hash(t)::hugeint)
                   from (select {cols} from {schema}.{table}) t""").fetchone()
                if schema=="main" and result!=original:
                    raise ValueError("Match projection mismatch in "+table)
                original=result
        db.execute("create table source_notice(notice varchar, license_text varchar)")
        db.execute("insert into source_notice values (?,?)",[NOTICE,(raw/"LICENSE.txt").read_text()])
        db.execute("detach source")
        install(db)
        checks=verify(db)
        checks["matches"],checks["through"]=db.execute("select count(*),max(date)::varchar from matches").fetchone()
        return checks
