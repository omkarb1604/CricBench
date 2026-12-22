"""Explicit manual downloads, never run on import."""
from zipfile import ZipFile
from .builder import EVENT_ARCHIVES


def index(path):
    suffix = ".yaml" if path.name.startswith("all_male") else ".json"
    result = {}
    with ZipFile(path) as archive:
        for item in archive.infolist():
            if item.filename.endswith(suffix):
                key = item.filename[:-len(suffix)]
                if not key.isascii() or not key.isdigit() or key in result or not item.file_size:
                    raise ValueError(f"Unexpected or duplicate match {item.filename}")
                result[key] = (item.CRC,item.file_size)
        if not result or archive.testzip() is not None:
            raise ValueError(f"Empty or damaged archive {path.name}")
    return result


def download(folder):
    import requests
    for name in ("all_male.zip", *EVENT_ARCHIVES):
        url = "https://cricsheet.org/downloads/" + name
        target = folder/name
        with requests.get(url,stream=True,timeout=(12,120),allow_redirects=False) as response:
            if response.status_code != 200:
                raise RuntimeError(f"{name} HTTP {response.status_code}")
            with target.open("xb") as out:
                for block in response.iter_content(1024*1024):
                    out.write(block)
        print(name, len(index(target)), "matches",flush=True)


def compare(previous, incoming):
    changes = {}
    for name in ("all_male.zip", *EVENT_ARCHIVES):
        old = next(previous.glob("all_male*.zip")) if name=="all_male.zip" else previous/name
        a,b = index(old),index(incoming/name)
        removed = a.keys()-b.keys()
        if removed:
            raise ValueError(f"{name} missing {len(removed)} matches, review before activation: {sorted(removed)[:10]}")
        changes[name] = dict(added=sorted(b.keys()-a.keys()),
                             revised=sorted(k for k in a.keys() & b.keys() if a[k]!=b[k]))
    return changes


class Updated:
    provider = "cricsheet"

    def __init__(self, previous, incoming):
        from pathlib import Path
        from pipelines.ingest import digest
        self.revision = "manual-"+digest({p.name:p.read_text() for p in Path(__file__).parent.glob("*.py")})
        self.previous,self.incoming = previous,incoming

    def acquire(self,folder):
        import shutil
        labels = {}
        for p in self.previous.rglob("*"):
            if p.is_file() and p.suffix!=".zip":
                key=p.relative_to(self.previous)
                (folder/key).parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(p,folder/key)
                labels[key.as_posix()]="Retained player inputs"
        for name in ("all_male.zip",*EVENT_ARCHIVES):
            shutil.copyfile(self.incoming/name,folder/name)
            labels[name]="https://cricsheet.org/downloads/"+name
        if (self.incoming/"player_style_overrides.csv").exists():
            shutil.copyfile(self.incoming/"player_style_overrides.csv",folder/"player_style_overrides.csv")
        return labels

    def build(self,inputs,output):
        from .builder import rebuild
        rebuild(inputs,output,4)

    @staticmethod
    def validate(output):
        import json
        import duckdb
        from .audit import check_bowling
        from semantic_layer import install
        from semantic_layer.verify import verify
        summary=json.loads((output/"summary.json").read_text())
        with duckdb.connect(str(output/"cricsheet.duckdb"),read_only=True) as db:
            check_bowling(db)
            install(db)
            checked=verify(db)
            if db.execute("select count(*) from deliveries where striker_id is null or bowler_id is null or non_striker_id is null").fetchone()[0]:
                raise ValueError("Missing delivery IDs")
            if db.execute("select count(distinct event_name) from match_events").fetchone()[0]!=2:
                raise ValueError("Missing event data")
        return dict(rows=summary["row_counts"],through=summary["latest_match"],
                    coverage=summary["populated_delivery_fields"],scoring=checked)
