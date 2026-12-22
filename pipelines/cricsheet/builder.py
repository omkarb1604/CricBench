"""Build from frozen inputs into an isolated candidate directory."""
from __future__ import annotations

import csv
import json
import re
import shutil
import tempfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from pathlib import Path
from zipfile import ZipFile

import duckdb

from . import parser as build
from .player_identity import archive_player_usage, load_style_overrides
FILES = {
    "players": "players.csv",
    "matches": "all_match_info.csv",
    "playing_11s": "all_playing_11s.csv",
    "deliveries": "bbb_merged.csv",
}
INTEGERS = set("""
balls_per_over match_number season_year
innings over ball_in_over delivery_number runs_off_bat extras total_runs
legal_delivery ball_faced is_four is_six is_boundary is_wicket dot_ball batting_team_won
striker_batting_position non_striker_batting_position striker_runs_so_far striker_balls_faced_so_far
non_striker_runs_so_far non_striker_balls_faced_so_far partnership_number partnership_balls
partnership_runs partnership_boundary_runs partnership_dots bowler_spell_number bowler_balls_so_far
bowler_runs_conceded bowler_wickets bowler_runs_conceded_so_far
bowler_wickets_so_far bowler_dots_so_far bowler_boundaries_conceded_so_far over_has_wicket
bowler_position legal_balls_so_far match_overs_reduced spin_balls_so_far pace_balls_so_far
""".split())
DOUBLES = set("legal_balls_remaining winner_runs winner_wickets winner_innings wides noballs byes legbyes penalty".split())
EVENT_ARCHIVES = {
    "icc_mens_cricket_world_cup_male_json.zip": "ICC Men's Cricket World Cup",
    "icc_mens_t20_world_cup_male_json.zip": "ICC Men's T20 World Cup",
}


def count_source_deliveries(archive, files):
    marker = re.compile(rb"(?m)^ +actual_delivery:")
    with ZipFile(archive) as source:
        return sum(len(marker.findall(source.read(name))) for name in files)


def build_shard(archive, directory, player_csv, names, shared, overrides):
    directory.mkdir()
    players = build.pd.read_csv(player_csv)
    matches, lineups, deliveries = build._run_yaml_pipeline(
        archive, build.competition_tag(archive), players, output_dir=directory,
        yaml_files=names, shared_names=shared, override_path=overrides, strict=True,
    )
    return len(matches), len(lineups), deliveries


def sql_identifier(value):
    return '"' + value.replace('"', '""') + '"'


def ingest_events(db, paths, archive_ids):
    db.execute("""
        CREATE TABLE match_events (
            match_id VARCHAR PRIMARY KEY, event_name VARCHAR, edition VARCHAR,
            edition_year INTEGER, stage VARCHAR, match_number BIGINT, source_archive VARCHAR
        )
    """)
    source_rows = []
    for path in paths:
        event_name = EVENT_ARCHIVES[path.name]
        with ZipFile(path) as archive:
            for name in archive.namelist():
                if not name.endswith(".json") or name[:-5] not in archive_ids:
                    continue
                info = json.loads(archive.read(name))["info"]
                event = info.get("event") or {}
                year = max(int(date[:4]) for date in info["dates"])
                number = event.get("match_number")
                source_rows.append((
                    name[:-5], event_name, str(info.get("season") or year), year,
                    event.get("stage") or event.get("group"),
                    number if isinstance(number, int) else None, path.name,
                ))
    if source_rows:
        db.executemany("INSERT INTO match_events VALUES (?, ?, ?, ?, ?, ?, ?)", source_rows)
        db.execute("""
            UPDATE match_events e SET edition_year = years.year
            FROM (SELECT event_name, edition, MAX(edition_year) AS year
                  FROM match_events GROUP BY event_name, edition) years
            WHERE e.event_name = years.event_name AND e.edition = years.edition
        """)


def load_csv_table(db, table, paths):
    with paths[0].open(encoding="utf-8", newline="") as csv_file:
        headers = next(csv.reader(csv_file))
    names = [value.lower().replace(" ", "_") for value in headers]
    types = {
        original: "DOUBLE" if name in DOUBLES
        else "BIGINT" if name in INTEGERS else "VARCHAR"
        for original, name in zip(headers, names)
    }
    projections = []
    join = " LEFT JOIN match_events e ON e.match_id = src.match_id" if table in ("matches", "deliveries") else ""
    for original, name in zip(headers, names):
        field = f"src.{sql_identifier(original)}"
        if join and name in ("event", "season", "match_number"):
            event_field = {"event": "event_name", "season": "edition", "match_number": "match_number"}[name]
            field = f"COALESCE(e.{event_field}, {field})"
        if name in ("striker_batting_hand", "non_striker_batting_hand", "bowler_bowling_type"):
            field = f"NULLIF({field}, 'nan')"
        projections.append(f"{field} AS {sql_identifier(name)}")
    db.execute(
        f"""CREATE TABLE {table} AS SELECT {', '.join(projections)}
            FROM read_csv(?, columns={types!r}, header=true, auto_detect=false,
                          delim=',', quote='"', escape='"') src{join}""",
        [[str(path) for path in paths]],
    )


def ingest_identities(db, usage, shared, overrides):
    db.execute("""
        CREATE TABLE player_identities (
            player_id VARCHAR, player VARCHAR, teams VARCHAR[], match_count INTEGER,
            batting_hand VARCHAR, bowling_type VARCHAR,
            PRIMARY KEY (player_id, player)
        )
    """)
    legacy = {name: (hand, bowling) for name, hand, bowling in db.execute("SELECT * FROM players").fetchall()}
    rows = []
    for name, profiles in usage.items():
        hand, bowling = (None, None) if name in shared else legacy.get(name, (None, None))
        for player_id, profile in profiles.items():
            if player_id:
                override = overrides.get(player_id, {})
                rows.append((
                    player_id, name, sorted(profile.teams), profile.matches,
                    build.BATTING_FILES.get(override.get("batting_code"), hand),
                    build.BOWLING_FILES.get(override.get("bowling_code"), bowling),
                ))
    db.executemany("INSERT INTO player_identities VALUES (?, ?, ?, ?, ?, ?)", rows)


def ingest_profiles(db, source):
    db.execute("""
        CREATE TABLE player_profiles (
            player_id VARCHAR PRIMARY KEY, birth_date DATE, full_name VARCHAR, cricinfo_id VARCHAR,
            playing_role VARCHAR
        )
    """)
    db.execute("""
        INSERT INTO player_profiles
        SELECT ids.player_id, p.birth_date::DATE, p.full_name, p.cricinfo_id, p.playing_role
        FROM (SELECT DISTINCT player_id FROM player_identities) ids
        LEFT JOIN read_csv(?, header=true, all_varchar=true) p USING (player_id)
    """, [str(source)])


def validate(db, archive_ids, source_rows, parsed_rows):
    ids = [row[0] for row in db.execute("SELECT match_id FROM matches").fetchall()]
    if len(ids) != len(archive_ids) or set(ids) != archive_ids:
        raise ValueError("Published match IDs do not reconcile with the source archive")
    counts = {table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
              for table in (*FILES, "match_events", "player_identities", "player_profiles")}
    if (counts["matches"], counts["playing_11s"], counts["deliveries"]) != parsed_rows:
        raise ValueError(f"DuckDB record counts do not reconcile with the parser: {counts}")
    if source_rows != counts["deliveries"]:
        raise ValueError(f"Expected {source_rows} source deliveries, got {counts['deliveries']}")
    for table in ("playing_11s", "deliveries"):
        if db.execute(f"SELECT 1 FROM {table} ANTI JOIN matches USING (match_id) LIMIT 1").fetchone():
            raise ValueError(f"Found {table} rows with no match")
    if db.execute("""
        SELECT 1 FROM deliveries
        GROUP BY match_id, innings
        HAVING MIN(delivery_number) != 1 OR MAX(delivery_number) != COUNT(*)
            OR COUNT(DISTINCT delivery_number) != COUNT(*)
        LIMIT 1
    """).fetchone():
        raise ValueError("Delivery numbers must be consecutive and unique within an innings")
    coverage = db.execute("""
        SELECT count(striker_id), count(non_striker_id), count(bowler_id),
               count(striker_batting_hand), count(non_striker_batting_hand), count(bowler_bowling_type)
        FROM deliveries
    """).fetchone()
    fields = ("striker_id", "non_striker_id", "bowler_id",
              "striker_batting_hand", "non_striker_batting_hand", "bowler_bowling_type")
    since, through = db.execute("SELECT MIN(date), MAX(date) FROM matches").fetchone()
    latest = db.execute("SELECT match_id, team1, team2 FROM matches WHERE date = ? ORDER BY match_id", [through]).fetchall()
    return {"row_counts": counts, "populated_delivery_fields": dict(zip(fields, coverage)),
            "first_match": since, "latest_match": through, "latest_matches": latest}


def rebuild(inputs, release, workers):
    archive = next(inputs.glob("all_male*.zip"))
    events = [inputs / name for name in EVENT_ARCHIVES]
    with tempfile.TemporaryDirectory(dir=release) as tmp:
        work = Path(tmp)
        snapshot = inputs
        override_path = snapshot / "player_style_overrides.csv"
        seed = snapshot / "legacy_players.csv"
        if seed.exists():
            shutil.copyfile(seed, work / "players.csv")
        build.build_players(work, snapshot)
        with ZipFile(archive) as source:
            entries = sorted((item for item in source.infolist() if item.filename.endswith(".yaml")),
                             key=lambda item: item.filename)
        if not entries:
            raise ValueError("Expected a full Cricsheet YAML archive")
        archive_ids = {item.filename[:-5] for item in entries}
        total = sum(item.file_size for item in entries)
        shards = defaultdict(list)
        offset = 0
        for item in entries:
            shards[min(workers - 1, workers * offset // total)].append(item.filename)
            offset += item.file_size
        usage = archive_player_usage(archive)
        shared = {name for name, identities in usage.items() if len(identities) > 1}
        print(f"Parsing {len(entries):,} matches in {len(shards)} batches", flush=True)

        with ThreadPoolExecutor(max_workers=1) as checksum_worker, ProcessPoolExecutor(max_workers=len(shards)) as pool:
            source_count = checksum_worker.submit(count_source_deliveries, archive, [item.filename for item in entries])
            jobs = {
                pool.submit(build_shard, archive, work / f"batch-{index}", work / 'players.csv',
                            names, shared, override_path): index for index, names in shards.items()
            }
            results = []
            for future in as_completed(jobs):
                counts = future.result()
                results.append(counts)
                print(f"Batch {jobs[future] + 1}: {counts[0]:,} matches, {counts[2]:,} deliveries", flush=True)
            parsed_rows = tuple(sum(values) for values in zip(*results))
            source_rows = source_count.result()
        (work / "parse_counts.json").write_text(json.dumps({
            "parsed_rows": parsed_rows, "source_rows": source_rows,
        }) + "\n", encoding="utf-8")

        database = release / "cricsheet.duckdb"
        print("Loading and validating DuckDB", flush=True)
        with duckdb.connect(str(database)) as db:
            db.execute("SET memory_limit = '1GB'")
            db.execute("SET threads = 2")
            db.execute("SET preserve_insertion_order = false")
            db.execute("SET temp_directory = ?", [str(work / "duckdb-spill")])
            ingest_events(db, events, archive_ids)
            for table, filename in FILES.items():
                paths = [work / filename] if table == "players" else [
                    work / f"batch-{index}" / filename for index in shards
                ]
                load_csv_table(db, table, paths)
            ingest_identities(db, usage, shared, load_style_overrides(override_path))
            ingest_profiles(db, snapshot / "player_profiles.csv")
            metadata = validate(db, archive_ids, source_rows, parsed_rows)
        (release / "summary.json").write_text(json.dumps(metadata, indent=2) + "\n")
