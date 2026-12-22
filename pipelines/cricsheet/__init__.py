"""Read the active, verified Cricsheet snapshot without relying on a symlink."""


def connect():
    """Pin the release once for the life of the read-only DuckDB connection."""
    import duckdb
    from pipelines.ingest import Store

    store = Store()
    release = store.current("cricsheet")
    return duckdb.connect(str(store.folder(release) / "cricsheet.duckdb"), read_only=True)
