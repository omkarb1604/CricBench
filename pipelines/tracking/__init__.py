"""Read local trajectory data, optionally with provisional fixture links."""
from pipelines.ingest import Store


def connect(with_fixtures=False):
    import duckdb
    store = Store()
    db = duckdb.connect(str(store.folder(store.current("tracking"))/"tracking.duckdb"),
                        read_only=True)
    if with_fixtures:
        from .plan import link
        link(db, store.folder(store.current("cricsheet"))/"cricsheet.duckdb")
    return db
