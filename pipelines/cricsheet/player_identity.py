"""Cricsheet player identities and source-verified style overrides."""

from __future__ import annotations

import csv
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field


@dataclass
class PlayerUsage:
    matches: int = 0
    recent_matches: int = 0
    teams: set[str] = field(default_factory=set)


def archive_player_usage(zip_path, start="", end=""):
    """Index exact lineup names by ID without parsing ball-by-ball YAML."""
    import yaml

    # Cricsheet IDs are literal strings, including eight-digit IDs with leading zeros.
    loader = getattr(yaml, "CBaseLoader", yaml.BaseLoader)
    usage = defaultdict(dict)
    with zipfile.ZipFile(zip_path) as archive:
        for name in archive.namelist():
            if not name.endswith(".yaml"):
                continue
            with archive.open(name) as source:
                header = []
                for line in source:
                    if line.rstrip() == b"innings:":
                        break
                    header.append(line)
            info = (yaml.load(b"".join(header), Loader=loader) or {}).get("info", {})
            people = (info.get("registry") or {}).get("people") or {}
            dates = info.get("dates") or []
            played = str(dates[0]) if dates else ""
            recent = bool(played and start <= played <= end)
            for team, lineup in (info.get("players") or {}).items():
                for player in lineup or []:
                    entry = usage[player].setdefault(people.get(player), PlayerUsage())
                    entry.matches += 1
                    entry.recent_matches += recent
                    entry.teams.add(team)
    return usage


def load_style_overrides(path):
    with path.open(encoding="utf-8", newline="") as file:
        overrides = {}
        for row in csv.DictReader(file):
            player_id = row["cricsheet_id"]
            if not re.fullmatch(r"[0-9a-f]{8}", player_id) or player_id in overrides:
                raise ValueError(f"Invalid or duplicate player ID in {path}: {player_id}")
            if not row["source"] or not (row["batting_code"] or row["bowling_code"]):
                raise ValueError(f"Style override requires a source and at least one code: {player_id}")
            overrides[player_id] = row
    return overrides
