"""Capture exact match-day registry IDs, including players who never face or bowl."""
import csv
import json
from datetime import datetime, timezone
from zipfile import ZipFile
import yaml
from pipelines.ingest import Store, ROOT


def extract(archive, target):
    loader = getattr(yaml, "CBaseLoader", yaml.BaseLoader)
    with ZipFile(archive) as source, target.open("w", newline="", encoding="utf8") as out:
        writer = csv.writer(out)
        writer.writerow(["match_id", "team", "alias", "player_id"])
        for name in sorted(source.namelist()):
            if not name.endswith(".yaml"):
                continue
            with source.open(name) as stream:
                header = []
                for line in stream:
                    if line.rstrip() == b"innings:":
                        break
                    header.append(line)
            info = yaml.load(b"".join(header), Loader=loader)["info"]
            people = info.get("registry", {}).get("people", {})
            for team, players in info.get("players", {}).items():
                for alias in players:
                    writer.writerow([name[:-5], team, alias, people.get(alias)])


if __name__ == "__main__":
    store = Store()
    release = store.current("cricsheet")
    source = store.folder(release, raw=True)
    folder = ROOT / "data/player_inputs"
    register = folder / "register.csv"
    registered = datetime.fromtimestamp(register.stat().st_mtime, timezone.utc).date()
    (folder / "parent.json").write_text(json.dumps(dict(id=release["id"],register_date=str(registered))))
    extract(next(source.glob("all_male*.zip")), ROOT / "data/player_inputs/lineups.csv")
