"""Open the verified player snapshot together with its matching cricket tables."""


def connect():
    import duckdb
    import json
    from pipelines.ingest import Store
    from .provider import attach
    store = Store()
    release = store.current("players")
    cricket = store.current("cricsheet")
    parent = json.loads((store.folder(release, raw=True) / "parent.json").read_text())
    if cricket["id"] != parent["id"]:
        raise ValueError("Player Master is stale. Rebuild it for this Cricsheet release.")
    db = duckdb.connect(str(store.folder(release) / "players.duckdb"), read_only=True)
    try:
        attach(db, store.folder(cricket) / "cricsheet.duckdb")
        from .bowling import install_master
        install_master(db)
    except Exception:
        db.close()
        raise
    return db
