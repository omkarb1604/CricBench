"""Resolve identities strictly by provider keys. Retain separate source observations."""
import csv
import json
import re
import uuid
from collections import defaultdict
from datetime import datetime

from .fetch import URL

FIELDS = ("full_name", "batting_hand", "bowling_arm", "bowling_style",
          "country", "birth_date", "playing_role")


def internal(key):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "https://cricsheet.org/register/" + key))


def styles(a, key):
    return list(dict.fromkeys(b["description"].strip() for b in a.get(key) or []
                              if b.get("description") and b["description"].lower() not in ("null", "unknown")))


def arm(style):
    text = style.lower().replace("-", " ")
    if "left arm" in text or "left hand" in text:
        return "Left"
    if "right arm" in text or "right hand" in text or text.startswith("legbreak"):
        return "Right"
    return None


def date_of_birth(a):
    try:
        return datetime.strptime(a.get("displayDOB") or "", "%d/%m/%Y").date().isoformat()
    except ValueError:
        return None


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def resolve(inputs, base, countries):
    register = list(csv_rows(inputs / "register.csv"))
    index = {r["identifier"]: r for r in register}
    if len(index) != len(register):
        raise ValueError("Duplicate Register identifier")
    providers = [k for k in register[0] if k.startswith("key_")]
    owners = defaultdict(set)
    for r in register:
        for col in providers:
            if r[col]:
                owners[re.sub(r"_\d+$", "", col[4:]), r[col]].add(r["identifier"])
    responses = {}
    with (inputs / "espn.jsonl").open() as f:
        for line in f:
            item = json.loads(line)
            if item.get("error") and item["id"] in responses and "error" not in responses[item["id"]]:
                continue
            responses[item["id"]] = item
    overrides = {r["cricsheet_id"]: r for r in csv_rows(inputs / "player_style_overrides.csv")}
    out = defaultdict(list)
    asof = json.loads((inputs / "parent.json").read_text())["register_date"]
    for key, alias, name, birth, role, old, hand, style in base:
        pid = internal(key)
        r = index.get(key, {})
        espn = r.get("key_cricinfo") or None
        a = responses.get(espn, {})
        conflict = bool(espn and len(owners["cricinfo", espn]) != 1)
        if espn == "1093631":
            conflict |= (key != "44a5f2b2" or a.get("displayName") != "Hamza Khan"
                         or str(birth) != date_of_birth(a))
        if conflict:
            out["issues"].append((pid, "identity", espn, "ambiguous ESPN mapping"))
            espn, a = None, {}
        unsafe = bool(old and old != espn)
        if unsafe:
            out["issues"].append((pid, "previous ESPN ID", old, "superseded or unverified"))
        out["links"].append((pid, "cricsheet", key, asof, True))
        for col in providers:
            value = r.get(col)
            if not value:
                continue
            provider = re.sub(r"_\d+$", "", col[4:])
            if (provider == "cricinfo" and value == "1093631" and value != espn) or len(owners[provider, value]) != 1:
                continue
            out["links"].append((pid, provider, value, asof, not col[-1].isdigit()))
        if unsafe or conflict:
            name = role = birth = None
        ov = overrides.get(key, {})
        if old and old != espn and (old in ov.get("source", "") or not ov):
            if not ov or ov.get("batting_code"):
                hand = None
            if not ov or ov.get("bowling_code"):
                style = None
        checked = a.get("observed")
        source = URL + espn if espn else "Cricsheet Register"
        reason = ("conflicting sources" if conflict else "no verified ESPN ID" if not espn
                  else "pending lookup" if not checked else "request failed: " + a["error"]
                  if a.get("error") else "unpublished or unusable")
        team = a.get("team")
        flag = a.get("flag")
        country = team if team in countries and flag and flag == a.get("abbreviation") else None
        if team and not country:
            out["issues"].append((pid, "country", team, "team and flag require review"))
        bat = styles(a, "batStyle")
        bowl = styles(a, "bowlStyle")
        arms = {arm(x) for x in bowl} - {None}
        fresh = {"full_name": a.get("fullName"), "birth_date": date_of_birth(a),
                 "country": country, "playing_role": (a.get("position") or {}).get("name"),
                 "batting_hand": arm(bat[0]) if bat else None,
                 "bowling_arm": next(iter(arms)) if len(arms) == 1 else None,
                 "bowling_style": " / ".join(bowl) or None}
        if fresh["playing_role"] in ("Unknown", "Other"):
            fresh["playing_role"] = None
        if role in ("Unknown", "Other"):
            role = None
        if fresh["bowling_style"] in ("Right-arm bowler", "Left-arm bowler"):
            fresh["bowling_style"] = None
        if len(arms) > 1:
            fresh["bowling_arm"] = "Both"
        legacy = {"full_name": name, "birth_date": str(birth) if birth else None,
                  "playing_role": role, "batting_hand": hand, "bowling_style": style,
                  "bowling_arm": arm(style) if style else None}
        values = {}
        for field in FIELDS:
            new, prior = fresh[field], legacy.get(field)
            manual = ov.get("batting_code" if field == "batting_hand" else "bowling_code")
            is_style = field in ("batting_hand", "bowling_style", "bowling_arm")
            changed = new and prior and new != prior
            if changed and field in ("batting_hand", "bowling_arm"):
                out["issues"].append((pid, field, str(new), "differs from frozen " + str(prior)))
            if field == "birth_date" and changed:
                out["issues"].append((pid, field, new, "resolved: ESPN supersedes frozen " + prior))
            # Keep the detailed ESPN description unless its arm contradicts an override.
            clash = (field == "bowling_style" and fresh["bowling_arm"] and
                     legacy["bowling_arm"] and fresh["bowling_arm"] != legacy["bowling_arm"])
            use_old = prior and (not new or (is_style and manual and
                                              (field != "bowling_style" or clash)))
            value = prior if use_old else new
            values[field] = value
            if value:
                evidence = (ov["source"] if is_style and manual else "frozen Cricsheet inputs") if use_old else source
                out["facts"].append((pid, field, value, evidence, None if use_old else checked))
            else:
                why = reason
                if field == "country" and team:
                    why = "unverified affiliation"
                if key == "c65e0275":
                    why = "previous ESPN mapping rejected"
                out["gaps"].append((pid, field, source, checked, why))
        cb = r.get("key_cricbuzz")
        if cb and len(owners["cricbuzz", cb]) != 1:
            cb = None
        out["master"].append((pid, key, espn, cb or None,
                              values["full_name"] or r.get("name") or alias,
                              *(values[f] for f in FIELDS), style, team, flag))
    return out
