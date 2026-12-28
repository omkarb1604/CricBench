import argparse
from datetime import date

from pipelines.ingest import Store
from . import connect
from .provider import Tracking, validate
from .target import Additional, load_source, requested
from .plan import plan


def main():
    p = argparse.ArgumentParser(description="Work with local trajectory data. Only add --fetch contacts the source.")
    sub = p.add_subparsers(dest="command",required=True)
    sub.add_parser("build")
    sub.add_parser("verify")
    team = sub.add_parser("plan")
    team.add_argument("--team",required=True)
    team.add_argument("--until",type=date.fromisoformat,default=date.today())
    team.add_argument("--months",type=int,default=6)
    add = sub.add_parser("add")
    add.add_argument("--edition",required=True)
    add.add_argument("--innings",type=int,choices=[1,2,3,4],default=2)
    add.add_argument("--fetch",action="store_true")
    add.add_argument("urls",nargs="+")
    args = p.parse_args()
    store = Store()
    if args.command == "plan":
        with connect(True) as db:
            print("Cricsheet through",db.execute("select max(date) from cricket.matches").fetchone()[0])
            for row in plan(db,args.team,args.until,args.months):
                print(*row)
        return
    if args.command == "build":
        try:
            active = store.current("tracking")
        except LookupError:
            adapter = Tracking()
        else:
            adapter = Tracking(store.folder(active,raw=True))
        release = store.ingest(adapter)
    else:
        release = store.current("tracking")
        if args.command == "add":
            inputs = store.folder(release,raw=True)
            feed_source = load_source()
            urls = requested(args.urls, inputs, feed_source)
            print("Uncached matches", list(urls), "Maximum requests", len(urls)*args.innings)
            if not urls or not args.fetch:
                return
            release = store.ingest(Additional(inputs,args.edition,urls,args.innings,feed_source),attempts=1)
        if validate(store.folder(release)) != release["checks"]:
            raise ValueError("Release validation failed")
    print(store.folder(release),release["checks"])


if __name__ == "__main__":
    main()
