"""Fetch trajectory data only for explicitly selected scorecards."""
import csv
import json
import re
import time
from urllib.parse import urlsplit
from .provider import Tracking, match_date, manifests
from pipelines.ingest import ROOT

ENDPOINT = "https://feeds.example.invalid/sportz/cricket/xml/"


def scorecard_id(url):
    u = urlsplit(url.strip())
    if u.scheme != "https" or u.hostname not in {"alternate-scores.example.invalid", "scores.example.invalid"}:
        raise ValueError("Expected an HTTPS scorecard URL from a supported host")
    key = u.path.rstrip("/").split("/")[-1].split("-")[-1]
    match_date(key)
    return key


def requested(urls, inputs):
    listed = manifests(inputs)
    targets = {}
    for url in urls:
        key = scorecard_id(url)
        if key in listed and (inputs/listed[key][0]/"raw"/(key+".csv")).is_file():
            continue
        targets.setdefault(key, url)
    return targets


def parse(payload, innings):
    if isinstance(payload, list) and len(payload) == 1:
        payload = payload[0]
    data = payload.get("Commentary") if isinstance(payload,dict) else None
    if not isinstance(data,list):
        raise ValueError("No commentary list")
    rows = [dict(r,inning_no=innings) for r in data if r.get("Isball") is True]
    if not rows or len({int(r["Id"]) for r in rows}) != len(rows):
        raise ValueError("Empty or duplicate innings")
    return rows


def read_remote(url):
    import requests
    response = requests.get(url, timeout=30, allow_redirects=False)
    if response.status_code != 200:
        raise RuntimeError(f"Trajectory data request returned HTTP {response.status_code}. Stopped without retry.")
    return response.json()


def retrieve(key, cache, innings=2, get=read_remote, pause=time.sleep):
    match_date(key)
    if innings not in (1,2,3,4):
        raise ValueError("Specify expected innings explicitly")
    cache.mkdir(parents=True,exist_ok=True)
    rows = []
    for number in range(1, innings+1):
        dest = cache / f"{key}-{number}.json"
        if dest.exists():
            rows.extend(parse(json.loads(dest.read_text()), number))
            continue
        pause(2)
        payload = get(f"{ENDPOINT}{key}_commentary_all_{number}.json")
        rows.extend(parse(payload, number))
        tmp = dest.with_suffix(".part")
        tmp.write_text(json.dumps(payload))
        tmp.replace(dest)
    return rows


class Additional(Tracking):
    def __init__(self, source, slug, urls, innings):
        super().__init__(source)
        if not re.fullmatch("[a-z0-9-]+",slug):
            raise ValueError("Invalid edition")
        self.slug, self.urls, self.innings = slug, urls, innings

    def acquire(self, folder):
        labels = super().acquire(folder)
        listed = manifests(folder)
        for key,url in self.urls.items():
            if key != scorecard_id(url):
                raise ValueError("Wrong match")
            slug = listed[key][0] if key in listed else self.slug
            raw = folder/slug/"raw"/(key+".csv")
            if raw.exists():
                raise ValueError("Already cached")
            raw.parent.mkdir(parents=True,exist_ok=True)
            rows = retrieve(key,ROOT/"data/tracking_cache",self.innings)
            fields = sorted(set().union(*(r.keys() for r in rows)) | {"match_url","season_slug"})
            with raw.open("x",newline="",encoding="utf8") as f:
                writer = csv.DictWriter(f,fieldnames=fields)
                writer.writeheader()
                for row in rows:
                    writer.writerow(dict(row,match_url=url,season_slug=slug))
            labels[raw.relative_to(folder).as_posix()] = url
            if key not in listed:
                links = folder/slug/"links.csv"
                new = not links.exists()
                with links.open("a",newline="",encoding="utf8") as f:
                    writer = csv.writer(f)
                    if new:
                        writer.writerow(["match_url","match_id","season","season_slug"])
                    writer.writerow([url,key,slug,slug])
                rel = links.relative_to(folder).as_posix()
                labels[rel] = f"{self.provider}/{rel}"
        return labels
