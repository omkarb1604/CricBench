"""Portable CricBench launcher. All operations are local unless explicitly requested."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
HOME = ROOT / ".cricbench"
ENV = HOME / "venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
WHEELS = HOME / "wheels"
PROVIDERS = ("cricsheet","players","tracking","auction")


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def setup(args):
    if sys.implementation.name != "cpython" or not (3,9) <= sys.version_info[:2] <= (3,14):
        raise RuntimeError("Use CPython 3.9–3.14 with venv and pip")
    run(sys.executable,"-B","setup/check.py")
    if not PYTHON.exists():
        run(sys.executable,"-I","-B","-m","venv",str(ENV))
    run(PYTHON,"-I","-B","-c",
        "import sys,site,pathlib; assert sys.prefix != sys.base_prefix and not site.ENABLE_USER_SITE "
        "and pathlib.Path(sys.prefix).resolve()==pathlib.Path(sys.argv[1]).resolve(); print(sys.version)",ENV)
    pip = [PYTHON,"-I","-B","-m","pip","--isolated","--disable-pip-version-check","--no-cache-dir"]
    specs = ["--only-binary=:all:","--require-hashes","-r","requirements.txt"]
    if args.enrichment:
        specs.extend(["-r","requirements-enrichment.txt"])
    WHEELS.mkdir(exist_ok=True)
    if args.online:
        run(*pip,"download","--index-url","https://pypi.org/simple","-d",WHEELS,*specs)
    if not any(WHEELS.glob("*.whl")):
        raise RuntimeError("Supply wheels in .cricbench/wheels or approve setup --online")
    run(*pip,"install","--no-index","--find-links",WHEELS,"--no-compile",*specs)
    run(*pip,"check")
    run(PYTHON,"-I","-B","-c","import duckdb, pandas, yaml" +
        (", requests" if args.enrichment else ""))
    print("Environment ready:",PYTHON,flush=True)
    run(PYTHON,"-B",__file__,"status")


def status(store=None):
    from pipelines.ingest import Store
    import duckdb
    store = store or Store()
    installed = {}
    registry = store.releases/"registry.sqlite"
    if registry.is_symlink():
        raise ValueError("Linked registry")
    if registry.exists():
        with store.connection() as con:
            installed = dict(con.execute("select provider,id from active"))
    failed = False
    for name in PROVIDERS:
        if name not in installed:
            print(name,"not installed")
            continue
        try:
            with store.connection() as con:
                m = store._read(con,name,installed[name])
            if name == "players":
                import json
                parent = json.loads((store.folder(m,raw=True)/"parent.json").read_text())
                if installed.get("cricsheet") != parent["id"]:
                    raise ValueError("Mismatched Cricsheet parent")
            with duckdb.connect(str(store.folder(m)/(name+".duckdb")),read_only=True) as db:
                print(name,m["id"],len(db.execute("show tables").fetchall()),"relations")
        except Exception as error:
            print(name,"FAILED",error,file=sys.stderr)
            failed = True
    if failed:
        raise RuntimeError("Provider integrity check failed")


def refresh(args):
    from pipelines.ingest import Store
    store = Store()
    scope = args.provider
    if scope == "cricsheet":
        if args.fetch:
            from pipelines.cricsheet.refresh import refresh as collect
            print(collect(store)["status"])
        elif args.inbox:
            from pipelines.cricsheet.provider import Cricsheet
            if (store.releases/"registry.sqlite").exists() and store.history(scope):
                raise ValueError("Already installed. Use --fetch for updates.")
            print(store.ingest(Cricsheet(ROOT/"data/inbox"))["id"])
        else:
            print("Offline replay of retained Cricsheet data")
            run(PYTHON,"-B","-m","pipelines.cricsheet")
    elif scope == "players":
        store.current("cricsheet")
        if args.fetch:
            try:
                import requests
            except ImportError as exc:
                raise RuntimeError("Run setup --enrichment before player collection") from exc
            from pipelines.players import fetch, register
            from pipelines.players.provider import INPUTS
            register.download()
            run(PYTHON,"-B","-m","pipelines.players.lineups")
            observations = INPUTS/"espn.jsonl"
            offset = observations.stat().st_size if observations.exists() else 0
            fetch.collect(INPUTS)
            import json
            with observations.open("rb") as stream:
                stream.seek(offset)
                failures = sum(json.loads(line).get("error") not in (None,"404") for line in stream)
            if failures:
                raise RuntimeError(f"{failures} ESPN lookup errors. Review cache before activation.")
            if fetch.STOP.is_set():
                raise RuntimeError("ESPN stopped collection. Cached inputs retained, no activation.")
        run(PYTHON,"-B","-m","pipelines.players",*([] if args.fetch or args.inbox else ["--replay"]))
    elif scope == "tracking":
        run(PYTHON,"-B","-m","pipelines.tracking","build")
    elif scope == "auction":
        seed = [str(ROOT/"data/inbox/build_snapshot.zip")] if args.inbox else []
        run(PYTHON,"-B","-m","pipelines.auction","build",*seed)
    else:
        raise ValueError(scope)
    status()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action",required=True)
    install = sub.add_parser("setup",allow_abbrev=False,help="Create an isolated environment using local wheels")
    install.add_argument("--online",action="store_true",help="Download pinned wheels from PyPI")
    install.add_argument("--enrichment",action="store_true",help="Include optional HTTP dependencies")
    sub.add_parser("status",help="Check installed snapshots and identify absent providers")
    sub.add_parser("test",help="Run offline tests")
    update = sub.add_parser("refresh",allow_abbrev=False,help="Replay a provider offline by default")
    update.add_argument("provider",choices=PROVIDERS)
    mode = update.add_mutually_exclusive_group()
    mode.add_argument("--inbox",action="store_true",help="Build from staged inputs")
    mode.add_argument("--fetch",action="store_true",help="Download approved match archives and player updates for cricsheet, or only player updates for players")
    sub.add_parser("catalog").add_argument("--provider",choices=PROVIDERS)
    for name in ("tracking","releases","auction","benchmark","pack"):
        sub.add_parser(name,add_help=False).add_argument("args",nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.action=="refresh":
        if args.fetch and args.provider not in ("players","cricsheet"):
            parser.error("--fetch applies to cricsheet or players. Use tracking add with selected scorecard URLs for trajectory data.")
        if args.inbox and args.provider=="tracking":
            parser.error("tracking uses its retained snapshot or data/tracking_seed")
    if any(p.is_symlink() for p in (HOME,ENV,WHEELS,HOME/"tmp")):
        raise RuntimeError("Linked environment paths are unsupported")
    tmp = HOME/"tmp"
    tmp.mkdir(parents=True,exist_ok=True)
    os.environ.update(TMPDIR=str(tmp),TEMP=str(tmp),TMP=str(tmp),PYTHONNOUSERSITE="1",
                      PYTHONDONTWRITEBYTECODE="1",PIP_CONFIG_FILE=os.devnull)
    os.environ.pop("PYTHONPATH",None)
    if args.action=="setup":
        setup(args)
    elif not PYTHON.is_file():
        raise RuntimeError("Run python3 cricbench.py setup first")
    elif Path(sys.prefix).resolve()!=ENV.resolve():
        if os.environ.get("CRICBENCH_REEXEC")==str(ENV):
            raise RuntimeError("Invalid managed environment. Recreate it with setup.")
        os.environ["CRICBENCH_REEXEC"] = str(ENV)
        run(PYTHON,"-B",__file__,*sys.argv[1:])
    elif args.action=="status":
        status()
    elif args.action=="test":
        run(PYTHON,"-B","-m","unittest","discover","-s","tests")
    elif args.action=="refresh":
        refresh(args)
    else:
        module = {"tracking":"pipelines.tracking","auction":"pipelines.auction","releases":"engine.releases",
                  "pack":"distribution","benchmark":"benchmark","catalog":"semantic_layer"}[args.action]
        if args.action == "catalog":
            args.args = ["--provider",args.provider] if args.provider else []
        run(PYTHON,"-B","-m",module,*args.args)


if __name__=="__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except (RuntimeError,LookupError,ValueError,OSError,ImportError) as exc:
        sys.exit(f"CricBench: {exc}")
