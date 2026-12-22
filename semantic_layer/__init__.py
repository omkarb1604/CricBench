"""Read-only analytics with session-local DuckDB views."""
import json
from pathlib import Path

from pipelines.ingest import ROOT

SQL = Path(__file__).with_name("metrics.sql")


def install(db, attached=False):
    aliases = json.loads((ROOT / "config/competition_aliases.json").read_text())
    db.execute("create temp table competition_names(source_name varchar primary key, canonical varchar)")
    db.executemany("insert into competition_names values (?,?)", list(aliases.items()))
    if attached:
        for name in ("deliveries", "matches", "player_identities", "match_events"):
            db.execute(f"create temp view {name} as from cricket.{name}")
    db.execute(SQL.read_text())
    # A match-only pack contains no style evidence. Avoid treating the few
    # reviewed IPL examples in the code as a representative style sample.
    if db.execute("select 1 from information_schema.tables where table_name='source_notice'").fetchone():
        db.execute("""create or replace temp view ipl_families as
            select null::varchar player_id, null::varchar style,
                   null::varchar as family, null::varchar evidence where false""")


def connect(with_players=False):
    if with_players:
        from pipelines.players import connect as open_db
    else:
        from pipelines.cricsheet import connect as open_db
    db = open_db()
    try:
        install(db, with_players)
    except Exception:
        db.close()
        raise
    return db


def resolve_player(db, alias, team=None):
    rows = db.execute("""
        select distinct player_id from player_identities
        where lower(player)=lower(trim(?)) and (? is null or list_contains(teams,?))
        order by player_id
    """, [alias,team,team]).fetchall()
    if len(rows) != 1:
        raise LookupError(f"{alias!r} needs one exact ID, found {rows}")
    return rows[0][0]
