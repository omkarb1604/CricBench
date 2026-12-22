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
        for name in ("deliveries", "matches", "player_identities", "match_events", "playing_11s", "player_profiles", "players"):
            db.execute(f"create temp view {name} as from cricket.{name}")
    from pipelines.players.bowling import IPL_REVIEWS
    db.execute("create temp table ipl_families(player_id varchar primary key, style varchar, family varchar, evidence varchar)")
    before, after = SQL.read_text().split("-- INSTALL ANALYTICAL BALLS")
    db.execute(before)
    if not db.execute("select 1 from information_schema.tables where table_name='source_notice'").fetchone():
        db.executemany("insert into ipl_families select ?,?,bowling_family(?),?",
                       [(pid,style,style,"IPL review: "+name) for pid,(style,name) in IPL_REVIEWS.items()])
    if attached:
        db.execute(Path(__file__).with_name("master_balls.sql").read_text())
    else:
        db.execute("create temp view all_balls as from recorded_balls")
    db.execute(after)


def connect(with_players=None):
    if with_players is None:
        from pipelines.ingest import Store
        store = Store()
        try:
            with store.connection() as con:
                with_players = bool(con.execute("select 1 from active where provider='players'").fetchone())
        except LookupError:
            with_players = False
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
