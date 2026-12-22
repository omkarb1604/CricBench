"""Build an independent player snapshot pinned to an exact Cricsheet release."""
import csv
import json
import shutil
import tempfile
from pathlib import Path

import duckdb

from pipelines.ingest import ROOT, Store, digest
from .profiles import FIELDS, resolve

HERE = Path(__file__).parent
INPUTS = ROOT / "data/player_inputs"
SCHEMA = {
    "master": ("player_master", "cricsheet_id,espn_id,cricbuzz_id,display_name,"
               "full_name,batting_hand,bowling_arm,bowling_style,country,birth_date DATE,"
               "playing_role,frozen_bowling_type,espn_team,espn_flag"),
    "links": ("provider_ids", "provider,external_id,observed_on DATE,is_primary BOOLEAN"),
    "issues": ("identity_review", "field,candidate,reason"),
    "facts": ("field_provenance", "field,value,source,observed_at TIMESTAMPTZ"),
    "gaps": ("gaps", "field,source,last_attempt TIMESTAMPTZ,reason")
}


def load(db, path, schema, rows):
    table, fields = schema
    cols = ["cricbench_player_id"] + fields.split(",")
    definition = ", ".join(c if " " in c else c+" VARCHAR" for c in cols)
    db.execute(f"CREATE TABLE {table} ({definition})")
    if rows:
        with path.open("w", newline="", encoding="utf8") as f:
            csv.writer(f).writerows(rows)
        db.execute(f"INSERT INTO {table} SELECT * FROM read_csv(?,header=false,all_varchar=true,auto_detect=false,columns=" +
                   str({f"c{i}": "VARCHAR" for i in range(len(cols))}) + ")", [str(path)])


def attach(db, path):
    db.execute("ATTACH IF NOT EXISTS '" + str(path).replace("'", "''") + "' AS cricket (READ_ONLY)")
    actual = db.execute("select path from duckdb_databases() where database_name='cricket'").fetchone()
    if not actual or Path(actual[0]).resolve() != Path(path).resolve():
        raise ValueError("Already attached to a different cricket release")


def build(inputs, output, parent):
    config = json.loads((inputs / "policy.json").read_text())
    countries = config["player_type_priority"]["country_group_definition"]
    if len(set(countries)) != config["player_type_priority"]["country_group_size"]:
        raise ValueError("Check national priority group")
    with tempfile.TemporaryDirectory(dir=output) as tmp, duckdb.connect(str(output/"players.duckdb")) as db:
        db.execute("set temp_directory=?", [tmp])
        db.execute("set threads=4")
        attach(db, parent)
        db.execute("create temp table lineup as from read_csv(?, all_varchar=true)", [str(inputs/"lineups.csv")])
        for name, vals in (("nations", countries), ("leagues",config["priority_competitions"])):
            db.execute(f"create temp table {name} as select unnest(?) as label", [vals])
        db.execute("create temp table names(raw varchar primary key,label varchar)")
        db.executemany("insert into names values (?,?)", list(json.loads((inputs/"names.json").read_text()).items()))
        base = db.execute("""
            select player_id, min(player), full_name,birth_date,playing_role,cricinfo_id,
                   max(batting_hand),max(bowling_type)
            from cricket.player_identities join cricket.player_profiles using(player_id)
            group by all order by player_id
        """).fetchall()
        teams = {r[0] for r in db.execute("""
            select distinct team from lineup join cricket.matches using(match_id)
            where competition in ('International IT20','International T20','International ODI','International Test')
            and team not like '% XI'
        """).fetchall()}
        data = resolve(inputs,base,teams)
        for key, schema in SCHEMA.items():
            load(db,Path(tmp)/"rows.csv",schema,data[key])
        db.execute((HERE/"master.sql").read_text())
        if db.execute("""select count(*) from (
            (select match_id,team,player from cricket.playing_11s
             except all select match_id,team,alias from appearances)
            union all
            (select match_id,team,alias from appearances
             except all select match_id,team,player from cricket.playing_11s)
        )""").fetchone()[0]:
            raise ValueError("Lineup mismatch")
        for report in ("coverage","missing_fields","competition_coverage","exposure","identity_review","priority_coverage"):
            db.execute(f"COPY (FROM {report} ORDER BY ALL) TO ? (HEADER, FORMAT CSV)",
                       [str(output/(report+".csv"))])


def validate(output, parent):
    with duckdb.connect(str(parent), read_only=True) as src:
        master,aliases,ambiguous,lineups,deliveries = src.execute("""
            select count(distinct player_id), count(*),
                   (select count(*) from (select player from player_identities
                    group by player having count(distinct player_id)>1)),
                   (select count(*) from playing_11s), (select count(*) from deliveries)
            from player_identities
        """).fetchone()
    with duckdb.connect(str(output/"players.duckdb"), read_only=True) as db:
        checks = {
            "master": ("from player_master", master),
            "priorities": ("from follow_up", master),
            "unlinked": ("""from appearances a anti join player_aliases p
                using(cricbench_player_id,alias)""", 0),
            "no_provider": ("""from player_master m anti join provider_ids p
                on m.cricbench_player_id=p.cricbench_player_id and p.provider='cricsheet'""",0),
            "bad_age": ("from player_master where birth_date>current_date",0),
            "placeholder": ("from player_master where playing_role='Unknown'",0),
            "aliases": ("from player_aliases", aliases),
            "ambiguous": ("from ambiguous_aliases", ambiguous),
            "lineups": ("from appearances", lineups),
            "wrong_espn": ("from player_master where espn_id='1093631' and cricsheet_id<>'44a5f2b2'", 0),
            "duplicates": ("""from (select cricbench_player_id,field from (
                select cricbench_player_id,field from field_provenance union all
                select cricbench_player_id,field from gaps) group by all having count(*)<>1)""",0),
            "wrong_links": ("""from provider_ids i join player_master m using(cricbench_player_id)
                where i.provider='cricsheet' and i.external_id<>m.cricsheet_id""",0)
        }
        result = {}
        for name,(query,expected) in checks.items():
            result[name] = db.execute("select count(*) "+query).fetchone()[0]
            if result[name] != expected:
                raise ValueError((name,result[name],expected))
        result["deliveries"] = db.execute("select sum(deliveries) from exposure").fetchone()[0]
        counts = db.execute("select field, players, known from coverage").fetchall()
        if (result["deliveries"] != deliveries or len(counts) != len(FIELDS)
                or any(n!=master for _,n,_ in counts)):
            raise ValueError("Incorrect coverage denominators")
        result["known"] = {f:n for f,_,n in counts}
        return result


class PlayerMaster:
    provider = "players"

    def __init__(self, store, source=INPUTS):
        self.parent = store.current("cricsheet")
        self.raw = store.folder(self.parent,raw=True)
        self.db = store.folder(self.parent)/"cricsheet.duckdb"
        self.source = source
        self.revision = digest([(p.name,p.read_text()) for p in sorted(HERE.iterdir())
                                if p.suffix in (".py",".sql")])

    def acquire(self, folder):
        for name in ("register.csv","lineups.csv","espn.jsonl","parent.json"):
            shutil.copyfile(self.source/name,folder/name)
        if json.loads((folder/"parent.json").read_text())["id"] != self.parent["id"]:
            raise ValueError("Recreate lineup IDs for active release")
        shutil.copyfile(self.raw/"player_style_overrides.csv",folder/"player_style_overrides.csv")
        shutil.copyfile(ROOT/"config/competition_aliases.json",folder/"names.json")
        policy = json.loads((ROOT/"config/project.json").read_text())["coverage"]
        (folder/"policy.json").write_text(json.dumps(policy,sort_keys=True))
        return {p.name: "players/"+p.name for p in folder.iterdir()}

    def build(self, inputs, output):
        build(inputs,output,self.db)

    def validate(self, output):
        return validate(output,self.db)
