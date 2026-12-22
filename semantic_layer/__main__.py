"""Print a machine-readable catalog of verified local releases."""
import argparse
import json

import duckdb

from pipelines.ingest import Store
from . import install

COVERAGE = {
    "cricsheet": """
        select competition, min(date) as first_date, max(date) as last_date, count(*) as matches
        from matches group by competition order by competition""",
    "players": "select field,players,known from coverage order by field",
    "tracking": "select * from coverage order by all",
    "auction": "select * from season_coverage order by season",
}


def describe(db, provider):
    if provider == "cricsheet":
        install(db)
    elif provider == "players":
        from pipelines.players.bowling import install_master
        install_master(db)
    elif provider == "auction":
        from pipelines.auction import install_views
        install_views(db)
    tables = {}
    for name, in db.execute("show tables").fetchall():
        quoted = '"' + name.replace('"', '""') + '"'
        columns = db.execute(f"describe {quoted}").fetchall()
        tables[name] = {"columns": {r[0]: r[1] for r in columns},
                        "rows": db.execute(f"select count(*) from {quoted}").fetchone()[0]}
    result = db.execute(COVERAGE[provider])
    columns = [r[0] for r in result.description]
    return {"relations": tables, "coverage": [dict(zip(columns, r)) for r in result.fetchall()]}


def catalog(store, providers):
    reports = {}
    for provider in providers:
        try:
            release = store.current(provider)
        except LookupError as exc:
            if exc.args[0] not in (provider, "No releases installed"):
                raise
            reports[provider] = {"status": "not installed"}
            continue
        with duckdb.connect(str(store.folder(release) / (provider+".duckdb")), read_only=True) as db:
            reports[provider] = dict(status="installed", release=release["id"],
                                     checks=release["checks"], **describe(db,provider))
    return reports


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=COVERAGE)
    args = parser.parse_args()
    print(json.dumps(catalog(Store(), [args.provider] if args.provider else COVERAGE),
                     default=str, indent=2))
