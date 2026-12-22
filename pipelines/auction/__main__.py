"""Build, collect or validate an independent auction release."""
import argparse
from pathlib import Path

from pipelines.ingest import ROOT, Store
from . import ARCHIVE, Auction, compare, connect
from .annual import Annual, prepare
from .download import collect


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("build").add_argument("archive", nargs="?")
    commands.add_parser("verify").add_argument("--against")
    get = commands.add_parser("collect",allow_abbrev=False)
    get.add_argument("--season",required=True,type=int)
    get.add_argument("--pages",required=True,type=int)
    get.add_argument("--teams",nargs="+",type=int,default=[])
    get.add_argument("--details",action="store_true")
    get.add_argument("--evidence",action="store_true",help="Also collect IPL sold and Cricbuzz team pages")
    get.add_argument("--fetch",action="store_true")
    commands.add_parser("apply").add_argument("folder",type=Path)
    args = parser.parse_args()
    store = Store()
    if args.action=="collect":
        folder=collect(args.season,args.pages,args.teams,fetch=args.fetch,details=args.details,evidence=args.evidence)
        if folder:
            with connect() as db:
                prepare(db,folder)
        return
    if args.action=="build" and args.archive:
        if (store.releases/"registry.sqlite").exists() and store.history("auction"):
            raise ValueError("Already installed. Use auction apply for a new season.")
        print(store.ingest(Auction(args.archive))["checks"])
        return
    release=store.current("auction")
    raw=store.folder(release,raw=True)
    annual=bool(release["checks"].get("annual"))
    if args.action=="apply":
        folder=args.folder.resolve()
        if ROOT/"data" not in folder.parents:
            raise ValueError("Keep annual inputs in CricBench/data")
        print(store.ingest(Annual(raw,folder))["checks"])
    elif args.action=="build":
        print(store.ingest(Annual(raw) if annual else Auction(raw/ARCHIVE))["checks"])
    else:
        checks=(Annual if annual else Auction).validate(store.folder(release))
        if checks!=release["checks"]:
            raise ValueError("Auction checks differ")
        print(checks)
        if args.against:
            with connect() as db:
                print("Identical relations", compare(db, args.against))


if __name__ == "__main__":
    main()
