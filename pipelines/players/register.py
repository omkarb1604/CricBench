"""Download one authorised Cricsheet Register snapshot, with schema checks."""
import csv
import io
from pipelines.ingest import ROOT

URL = "https://cricsheet.org/register/people.csv"


def download(folder=None):
    import requests
    response = requests.get(URL, timeout=40, allow_redirects=False)
    if response.status_code != 200:
        raise RuntimeError(f"Register HTTP {response.status_code}")
    rows = csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")))
    required = {"identifier", "name", "key_cricinfo", "key_cricbuzz"}
    if not required.issubset(rows.fieldnames or []) or not next(rows, None):
        raise ValueError("Invalid Register response")
    folder = folder or ROOT / "data/player_inputs"
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / "register.csv.part"
    tmp.write_bytes(response.content)
    tmp.replace(folder / "register.csv")


if __name__ == "__main__":
    download()
