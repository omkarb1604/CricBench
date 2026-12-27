"""Rebuild trajectory data tables from immutable per-match inputs without web access."""
import csv
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

import duckdb

from pipelines.ingest import ROOT, digest
from .codes import derive

HERE = Path(__file__).parent
SEED = ROOT / "data/tracking_seed"
COLUMNS = """match_id VARCHAR, season_slug VARCHAR, innings INTEGER, Id BIGINT,
    Batsman VARCHAR, Batsman_Name VARCHAR, Batsman_Style VARCHAR, Bowler VARCHAR,
    Bowler_Name VARCHAR, Non_Striker VARCHAR, Non_Striker_Name VARCHAR, UID VARCHAR,
    Over_No INTEGER, Ball VARCHAR, Ball_Number VARCHAR, Runs VARCHAR, Detail VARCHAR,
    Dismissed VARCHAR, Dismissal_Type VARCHAR, Extras_Runs VARCHAR, Shot_type VARCHAR,
    Shot_type_id VARCHAR, Commentary VARCHAR, Ball_Speed VARCHAR, Ball_Line_Length VARCHAR,
    ZAD VARCHAR, speed_kmph DOUBLE, speed_status VARCHAR, is_wide BOOLEAN, is_noball BOOLEAN,
    delivery_faced BOOLEAN, legal_delivery BOOLEAN, layout VARCHAR,
    p1 INTEGER,p2 INTEGER,p3 INTEGER,p4 INTEGER,p5 INTEGER,p6 INTEGER,
    deviation INTEGER,stump_line_class VARCHAR,stump_height_class VARCHAR,
    pitch_line_class VARCHAR,pitch_length_class VARCHAR,zone_number INTEGER,
    zone_name VARCHAR,angle INTEGER,distance_number INTEGER,distance_name VARCHAR"""
RAW = [col.split()[0] for col in COLUMNS.split(",")][4:26]


def match_date(key):
    match = re.fullmatch(r"[a-z]+([0-9]{8})[0-9]+", key)
    if not match:
        raise ValueError(f"Unexpected trajectory data match ID {key}")
    return datetime.strptime(match[1], "%m%d%Y").date()


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def manifests(inputs):
    matches = {}
    for path in sorted(inputs.glob("*/links.csv")):
        for row in records(path):
            key = row["match_id"]
            if key in matches and matches[key][0] != path.parent.name:
                raise ValueError(f"Multiple editions for {key}")
            if key not in matches or row["match_url"].startswith("https://alternate-scores.example.invalid/"):
                matches[key] = (path.parent.name, match_date(key), row["match_url"])
    return matches


def flatten(inputs, dest, matches):
    with dest.open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f)
        for path in sorted(inputs.glob("*/raw/*.csv")):
            key = path.stem
            slug = path.parent.parent.name
            if key not in matches or matches[key][0] != slug:
                raise ValueError(f"Unlisted match {key}")
            seen = set()
            for r in records(path):
                pair = int(r["inning_no"]), int(r["Id"])
                if pair in seen or (r.get("match_url") and key not in r["match_url"]):
                    raise ValueError(f"Conflicting or repeated delivery {key}/{pair}")
                seen.add(pair)
                writer.writerow([key,slug,*pair,*(r.get(k) for k in RAW),*derive(r)])
            if not seen:
                raise ValueError(f"Empty match {key}")


def build(inputs, output):
    matches = manifests(inputs)
    with tempfile.TemporaryDirectory(dir=output) as tmp, duckdb.connect(str(output/"tracking.duckdb")) as db:
        db.execute("set temp_directory=?", [tmp])
        db.execute("set threads=3")
        flat = Path(tmp)/"rows.csv"
        flatten(inputs,flat,matches)
        db.execute("create table balls ("+COLUMNS+")")
        db.execute("copy balls from ? (format csv,header false,auto_detect false)", [str(flat)])
        db.execute("create table fixtures(match_id varchar primary key,season_slug varchar,played date,match_url varchar)")
        db.executemany("insert into fixtures values (?,?,?,?)",[(k,*v) for k,v in matches.items()])
        db.execute("""create view match_coverage as
            select f.*, count(b.Id) deliveries, count(distinct innings) innings_seen,
                   count(speed_kmph) measured, count(p5) pitch_pairs,count(Shot_type) shots
            from fixtures f left join balls b using(match_id) group by all;
            create view coverage as select season_slug, count(*) listed,
                   count(*) filter(where deliveries>0) with_data, sum(deliveries) deliveries,
                   sum(measured) measured, sum(pitch_pairs) pitch_pairs, sum(shots) shots
            from match_coverage group by season_slug""")
        db.execute("""
            CREATE VIEW speed_review AS
                SELECT * FROM balls WHERE speed_kmph NOT BETWEEN 45 AND 165
                OR speed_status IN ('mph_unverified','invalid');
            CREATE VIEW screened_balls AS
                SELECT * REPLACE (CASE WHEN speed_kmph BETWEEN 45 AND 165 THEN speed_kmph END AS speed_kmph)
                FROM balls;
            CREATE MACRO release_side(code, bowling_arm) AS
            CASE WHEN code IS NULL OR code NOT BETWEEN 1 AND 39 OR bowling_arm IS NULL OR bowling_arm NOT IN ('Left','Right') THEN NULL
                 WHEN (code<=19)=(bowling_arm='Right') THEN 'Over the wicket'
                 ELSE 'Around the wicket' END;
            CREATE VIEW partial_coordinates AS
            SELECT match_id,innings,Id,Ball_Line_Length,
                   try_cast(split_part(Ball_Line_Length, ',', 2) AS INTEGER) AS possible_p3,
                   try_cast(split_part(Ball_Line_Length, ',', 3) AS INTEGER) AS possible_p4,
                   try_cast(split_part(Ball_Line_Length, ',', 4) AS INTEGER) AS possible_p5,
                   try_cast(split_part(Ball_Line_Length, ',', 5) AS INTEGER) AS possible_p6
            FROM balls WHERE layout='leading_blank';
            CREATE VIEW partial_pitch_review AS
            WITH history AS (
                SELECT match_id, innings, Id, Bowler,
                       lag(p3 IGNORE NULLS) OVER (
                           PARTITION BY match_id, innings, Bowler ORDER BY Id
                       ) AS previous_p3
                FROM balls WHERE nullif(trim(Bowler),'') IS NOT NULL
            )
            SELECT p.*, h.Bowler, h.previous_p3,
                   CASE WHEN possible_p3 BETWEEN 1 AND 39 AND previous_p3 BETWEEN 1 AND 39
                        THEN (possible_p3<=19)=(previous_p3<=19) END AS same_release_half
            FROM partial_coordinates p LEFT JOIN history h USING(match_id,innings,Id)
            WHERE array_length(string_split(p.Ball_Line_Length,','))=5
        """)
        for name in ("coverage","match_coverage"):
            db.execute(f"copy (from {name} order by all) to ? (header,format csv)", [str(output/(name+".csv"))])


def validate(output):
    with duckdb.connect(str(output/"tracking.duckdb"),read_only=True) as db:
        n, unique, speed, pitch, shots = db.execute("""select count(*),count(distinct(match_id,innings,Id)),
            count(speed_kmph),count(p5),count(Shot_type) from balls""").fetchone()
        if not n or n != unique or db.execute("select sum(deliveries) from coverage").fetchone()[0] != n:
            raise ValueError("Delivery keys or coverage failed")
        baseline = db.execute("""
            SELECT sum(deliveries),sum(measured),sum(pitch_pairs),sum(shots)
            FROM coverage WHERE season_slug IN ('ipl-2022','ipl-2023','ipl-2024','ipl-2025',
              'ipl-2026','t20-world-cup-2022','t20-world-cup-2024','t20-world-cup-2026')
        """).fetchone()
        if any(x is None or x < y for x,y in zip(baseline,(121439,92430,111495,30016))):
            raise ValueError("Historical tracking coverage lost")
        return dict(deliveries=n,speed=speed,pitch=pitch,shots=shots)


class Tracking:
    provider = "tracking"
    revision = digest([(p.name,p.read_text()) for p in sorted(HERE.glob("*.py"))])

    def __init__(self, source=SEED):
        self.source = source

    def acquire(self, folder):
        labels = {}
        for pattern in ("*/links.csv","*/raw/*.csv"):
            for path in self.source.glob(pattern):
                rel = path.relative_to(self.source)
                dest = folder/rel
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(path,dest)
                labels[rel.as_posix()] = f"{self.provider}/{rel.as_posix()}"
        return labels

    build = staticmethod(build)
    validate = staticmethod(validate)
