"""Version a coherent set of retained snapshots without copying provider data."""
import argparse
import hashlib
import json
from contextlib import contextmanager

import duckdb

from pipelines.ingest import ROOT, Store, digest, now

PROVIDERS = ("cricsheet", "players", "tracking", "auction")


def fingerprint(paths):
    return digest({p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in paths})


def versions():
    files = [p for folder in ("engine", "pipelines", "semantic_layer", "config")
             for p in (ROOT / folder).rglob("*") if p.suffix in (".py", ".sql", ".json")]
    metrics = [ROOT / p for p in ("semantic_layer/metrics.sql", "semantic_layer/__init__.py",
                                   "config/competition_aliases.json", "semantic_layer/master_balls.sql",
                                   "pipelines/players/bowling.py")]
    return dict(engine=(ROOT / "VERSION").read_text().strip(), code=fingerprint(files),
                metrics=fingerprint(metrics), duckdb=duckdb.__version__)


def open_db(paths, provider):
    if provider == "cricsheet" and "players" in paths:
        provider = "players"
    db = duckdb.connect(str(paths[provider]), read_only=True)
    try:
        if provider in ("players", "cricsheet"):
            from semantic_layer import install
            if provider == "players":
                from pipelines.players.provider import attach
                attach(db, paths["cricsheet"])
                from pipelines.players.bowling import install_master
                install_master(db)
            install(db, attached=provider == "players")
        elif provider == "auction":
            from pipelines.auction import install_views
            install_views(db)
        elif provider == "tracking" and "cricsheet" in paths:
            from pipelines.tracking.plan import link
            link(db, paths["cricsheet"])
        return db
    except Exception:
        db.close()
        raise


def inspect(paths, provider):
    with open_db(paths, provider) as db:
        schema = {}
        for name, in db.execute("show tables").fetchall():
            quoted = '"' + name.replace('"', '""') + '"'
            schema[name] = [list(row[:2]) for row in db.execute("describe "+quoted).fetchall()]
        report = {}
        if provider == "players":
            for table in ("ambiguous_aliases", "identity_review", "missing_fields"):
                report[table] = db.execute("select count(*) from "+table).fetchone()[0]
            report["missing_by_field"] = dict(db.execute(
                "select field,count(*) from missing_fields group by field").fetchall())
        elif provider == "tracking" and "cricsheet" in paths:
            report["unmatched_fixtures"], report["provisional_fixtures"] = db.execute("""
                select countif(c.tracking_match_id is null), count(c.tracking_match_id)
                from fixtures f left join fixture_candidates c on f.match_id=c.tracking_match_id
            """).fetchone()
        elif provider == "cricsheet":
            report["through"] = str(db.execute("select max(date) from matches").fetchone()[0])
        return dict(schema=digest(schema), relations={k:digest(v) for k,v in schema.items()},
                    report=report)


def active(con):
    return {p:i for p,i in con.execute("select provider,id from active") if p in PROVIDERS}


def assemble(store, con, ids):
    if not ids or not ids.keys() <= set(PROVIDERS):
        raise ValueError("Expected at least one installed CricBench provider")
    manifests = {p:store._read(con,p,i) for p,i in ids.items()}
    paths = {p:store.folder(m)/(p+".duckdb") for p,m in manifests.items()}
    policy = json.loads((ROOT/"config/project.json").read_text())["coverage"]
    if "players" in ids:
        raw = store.folder(manifests["players"],raw=True)
        if json.loads((raw/"parent.json").read_text())["id"] != ids.get("cricsheet"):
            raise ValueError("Player Master requires its exact Cricsheet parent")
        if json.loads((raw/"policy.json").read_text()) != policy:
            raise ValueError("Player coverage policy differs from installed inputs")
    data = {p:dict(**m, **inspect(paths,p)) for p,m in manifests.items()}
    return dict(format=1,versions=versions(),coverage_policy=policy,providers=data), paths


def load(con, key):
    if not con.execute("select 1 from sqlite_master where name='bundles'").fetchone():
        raise LookupError("No saved releases")
    row = con.execute("select manifest from bundles where id=?", (key,)).fetchone()
    if not row:
        raise LookupError(key)
    manifest = json.loads(row[0])
    if digest(manifest) != key:
        raise ValueError("Damaged release manifest")
    return manifest


def ids(manifest):
    return {p:m["id"] for p,m in manifest["providers"].items()}


def checked(store, con, key):
    saved = load(con,key)
    if saved["versions"] != versions():
        raise ValueError("Restore matching engine, metrics and DuckDB versions before replay")
    current, paths = assemble(store,con,ids(saved))
    if digest(current) != key:
        raise ValueError("Release mismatch. Restore matching code, dependencies and configuration.")
    return paths


def capture(store):
    with store.connection(write=True) as con:
        manifest,_ = assemble(store,con,active(con))
        key = digest(manifest)
        con.execute("create table if not exists bundles(id text primary key,created text,manifest text)")
        con.execute("insert or ignore into bundles values (?,?,?)",
                    (key,now(),json.dumps(manifest,sort_keys=True)))
        load(con,key)
        return key


def rollback(store, key):
    with store.connection(write=True) as con:
        targets = ids(load(con,key))
        if targets.keys() != active(con).keys():
            raise ValueError("Provider set changed. Use read-only replay instead.")
        checked(store,con,key)
        con.executemany("update active set id=? where provider=?",
                        [(i,p) for p,i in targets.items()])


@contextmanager
def replay(key, provider="cricsheet", store=None):
    store = store or Store()
    with store.connection() as con:
        paths = checked(store,con,key)
    if provider not in paths:
        raise LookupError(provider)
    with open_db(paths,provider) as db:
        yield db


def changes(before, after):
    report = {}
    for k in ("versions","coverage_policy"):
        if before[k] != after[k]:
            report[k] = [before[k],after[k]]
    for p in PROVIDERS:
        a,b = (m["providers"].get(p,{}) for m in (before,after))
        if a == b:
            continue
        fields = {k:[a.get(k),b.get(k)] for k in ("id","revision","schema","checks","report")
                  if a.get(k) != b.get(k)}
        for k in ("inputs","outputs","relations"):
            x,y = a.get(k,{}),b.get(k,{})
            fields[k] = sorted(n for n in x.keys() | y.keys() if x.get(n) != y.get(n))
        report[p] = fields
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action",required=True)
    for command in ("capture","list","show","verify","rollback","diff"):
        sub = commands.add_parser(command)
        if command not in ("capture","list"):
            sub.add_argument("key")
        if command == "diff":
            sub.add_argument("other")
    args = parser.parse_args()
    store = Store()
    if args.action == "capture":
        print(capture(store))
    elif args.action == "rollback":
        rollback(store,args.key)
        print("Activated",args.key)
    else:
        if args.action == "list" and not (store.releases/"registry.sqlite").exists():
            return
        with store.connection() as con:
            if args.action == "list":
                if not con.execute("select 1 from sqlite_master where name='bundles'").fetchone():
                    return
                current = active(con)
                installed = versions()
                for key,date in con.execute("select id,created from bundles order by created desc"):
                    saved = load(con,key)
                    matches = ids(saved) == current and saved["versions"] == installed
                    print(key,date,"current" if matches else "")
            elif args.action == "verify":
                print("Verified",args.key,*checked(store,con,args.key))
            elif args.action == "show":
                print(json.dumps(load(con,args.key),indent=2))
            else:
                print(json.dumps(changes(load(con,args.key),load(con,args.other)),indent=2))


if __name__ == "__main__":
    main()
