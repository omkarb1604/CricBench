"""Offline builds only. Network collection is deliberately separate."""
import argparse
import json
from pipelines.ingest import Store
from .provider import INPUTS, PlayerMaster, validate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--replay", action="store_true", help="Use retained provider inputs")
    args = parser.parse_args()
    store = Store()
    if args.verify:
        from . import connect
        with connect() as db:
            print(db.execute("SELECT * FROM coverage ORDER BY field").fetchall())
        release = store.current("players")
        if validate(store.folder(release),store.folder(store.current("cricsheet"))/"cricsheet.duckdb") != release["checks"]:
            raise ValueError("Release checks do not reconcile")
    else:
        source = store.folder(store.current("players"), raw=True) if args.replay else INPUTS
        release = store.ingest(PlayerMaster(store, source))
    print(release["id"], store.folder(release))
    print(json.dumps(release["checks"], indent=2))


if __name__ == "__main__":
    main()
