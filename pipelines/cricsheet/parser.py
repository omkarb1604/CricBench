"""Streaming Cricsheet parser adapted from the audited YAML pipeline."""
import zipfile
from pathlib import Path
import pandas as pd
from .player_identity import archive_player_usage, load_style_overrides

BOWLER_DISMISSALS = frozenset({
    "bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket",
})


def credited_wickets(first, second):
    return int(first in BOWLER_DISMISSALS) + int(second in BOWLER_DISMISSALS)


BATTING_FILES = {
    "L": "Left",
    "R": "Right",
}
BOWLING_FILES = {
    "LAC":  "Left Arm Chinaman",
    "LAFM": "Left Arm Fast Medium",
    "LAO":  "Left Arm Orthodox",
    "RAFM": "Right Arm Fast Medium",
    "RALS": "Right Arm Leg Spin",
    "RAOS": "Right Arm Off Spin",
}
SPIN_BOWLING_TYPES = {"Left Arm Chinaman", "Left Arm Orthodox", "Right Arm Leg Spin", "Right Arm Off Spin"}
PACE_BOWLING_TYPES = {"Left Arm Fast Medium", "Right Arm Fast Medium"}

# Nominal (uninterrupted) overs per innings by match_type, used as a fallback
# when a YAML innings has no reduced `target.overs` of its own.
NOMINAL_OVERS_BY_MATCH_TYPE = {"T20": 20, "IT20": 20, "ODI": 50, "ODM": 50}
TEST_MATCH_TYPES = {"Test", "MDM"}

def competition_tag(zip_path: Path) -> str:
    """'ilt_csv2.zip' → 'ilt'"""
    stem = zip_path.stem
    tag = ""
    for ch in stem:
        if ch.isalpha():
            tag += ch
        else:
            break
    return tag.lower() or stem.lower()


def build_players(output_dir, player_dir) -> pd.DataFrame:
    existing_path = output_dir / "players.csv"
    seed_path = existing_path
    if seed_path.exists():
        existing = pd.read_csv(seed_path)
    else:
        existing = pd.DataFrame(columns=["Player", "Batting Hand", "Bowling Type"])

    # Seed from existing file
    players: dict[str, dict] = {}
    for _, row in existing.iterrows():
        name = row["Player"]
        players[name] = {
            "Batting Hand": row["Batting Hand"] if pd.notna(row.get("Batting Hand")) else None,
            "Bowling Type": row["Bowling Type"] if pd.notna(row.get("Bowling Type")) else None,
        }

    # Augment from batters/ (both base files and _new files)
    batters_dir = player_dir / "batters"
    for code, hand in BATTING_FILES.items():
        for fname in [f"{code}.csv", f"{code}_new.csv"]:
            fpath = batters_dir / fname
            if not fpath.exists():
                continue
            df = pd.read_csv(fpath)
            for name in df["Player"].dropna().unique():
                if name not in players:
                    players[name] = {"Batting Hand": None, "Bowling Type": None}
                players[name]["Batting Hand"] = hand

    # Augment from bowlers/ (both base files and _new files)
    bowlers_dir = player_dir / "bowlers"
    for code, btype in BOWLING_FILES.items():
        for fname in [f"{code}.csv", f"{code}_new.csv"]:
            fpath = bowlers_dir / fname
            if not fpath.exists():
                continue
            df = pd.read_csv(fpath)
            for name in df["Player"].dropna().unique():
                if name not in players:
                    players[name] = {"Batting Hand": None, "Bowling Type": None}
                players[name]["Bowling Type"] = btype

    result = pd.DataFrame([
        {"Player": name, "Batting Hand": attrs["Batting Hand"], "Bowling Type": attrs["Bowling Type"]}
        for name, attrs in sorted(players.items())
    ])

    result.to_csv(existing_path, index=False)
    print(f"  {len(result):,} unique players  →  {existing_path}")
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Steps 2/3 – all_match_info.csv  +  all_playing_11s.csv
# ─────────────────────────────────────────────────────────────────────────────

INFO_COL_ORDER = [
    "competition", "match_id", "match_type", "balls_per_over",
    "team1", "team2", "gender", "season", "date",
    "event", "match_number", "venue", "city",
    "toss_winner", "toss_decision", "player_of_match",
    "umpire1", "umpire2", "reserve_umpire", "tv_umpire", "match_referee",
    "winner", "winner_runs", "winner_wickets",
    "outcome", "eliminator", "method", "bowl_out", "toss_uncontested", "winner_innings",
]

def _parse_yaml_match(
    data: dict, match_id: str, fallback_competition: str
) -> tuple[dict, list[dict], list[dict]]:
    """
    Parse a single loaded YAML match dict.
    Returns (info_dict, player_rows, delivery_rows).
    """

    info_raw = data.get("info", {})
    teams    = info_raw.get("teams", [])

    # ── Info dict ──────────────────────────────────────────────────────────────
    info: dict = {"match_id": match_id}

    # Use the competition name embedded in the YAML when present (e.g. "IPL", "Vitality Blast").
    # For international matches (no competition field), derive from team_type + match_type.
    yaml_competition = info_raw.get("competition")
    if yaml_competition:
        info["competition"] = yaml_competition
    elif info_raw.get("team_type") == "international":
        mt = info_raw.get("match_type", "")
        info["competition"] = f"International {mt}".strip() if mt else "International"
    else:
        info["competition"] = fallback_competition

    for key in ("balls_per_over", "gender", "season", "venue", "city", "match_type"):
        info[key] = info_raw.get(key)

    dates = info_raw.get("dates", [])
    info["date"] = str(dates[0]) if dates else None

    info["team1"] = teams[0] if len(teams) > 0 else None
    info["team2"] = teams[1] if len(teams) > 1 else None

    event_raw = info_raw.get("event")
    if isinstance(event_raw, dict):
        info["event"]        = event_raw.get("name")
        match_num            = event_raw.get("match_number")
        info["match_number"] = str(match_num) if match_num is not None else None
    else:
        info["event"]        = str(event_raw) if event_raw else None
        info["match_number"] = None

    toss = info_raw.get("toss", {})
    info["toss_winner"]      = toss.get("winner")
    info["toss_decision"]    = toss.get("decision")
    info["toss_uncontested"] = toss.get("uncontested")

    outcome_raw = info_raw.get("outcome", {})
    info["winner"]          = outcome_raw.get("winner")
    by = outcome_raw.get("by", {})
    info["winner_runs"]     = by.get("runs")
    info["winner_wickets"]  = by.get("wickets")
    info["winner_innings"]  = by.get("innings")
    info["outcome"]         = outcome_raw.get("result")   # 'no result' / 'draw' / 'tie'
    info["eliminator"]      = outcome_raw.get("eliminator")
    info["method"]          = outcome_raw.get("method")
    info["bowl_out"]        = outcome_raw.get("bowl_out")

    umpires = info_raw.get("umpires", []) or []
    info["umpire1"]          = umpires[0] if len(umpires) > 0 else None
    info["umpire2"]          = umpires[1] if len(umpires) > 1 else None
    # TV/reserve/referee not present in YAML v0.93; kept as None for schema consistency
    info["tv_umpire"]        = None
    info["reserve_umpire"]   = None
    info["match_referee"]    = None

    pom_list = info_raw.get("player_of_match") or []
    info["player_of_match"] = " / ".join(str(p) for p in pom_list) if pom_list else None

    # ── Player rows ────────────────────────────────────────────────────────────
    player_rows: list[dict] = []
    for team, player_list in (info_raw.get("players") or {}).items():
        for player in (player_list or []):
            player_rows.append({"match_id": match_id, "team": team, "player": player})

    # ── Delivery rows ─────────────────────────────────────────────────────────
    delivery_rows: list[dict] = []

    for i_num, inning_dict in enumerate(data.get("innings") or [], 1):
        inning_key   = list(inning_dict.keys())[0]
        inning       = inning_dict[inning_key]
        batting_team = inning.get("team")
        bowling_team = next((t for t in teams if t != batting_team), None)
        target       = inning.get("target") or {}
        innings_target_overs = target.get("overs")

        for delivery_dict in inning.get("deliveries") or []:
            d        = list(delivery_dict.values())[0]
            ball_str = str(d.get("actual_delivery", list(delivery_dict.keys())[0]))
            parts    = ball_str.split(".")

            runs        = d.get("runs") or {}
            extras_dict = d.get("extras") or {}

            # wicket can be a dict (single dismissal) or a list (two dismissals on one ball)
            wicket_raw = d.get("wicket")
            if isinstance(wicket_raw, list):
                w1 = wicket_raw[0] if len(wicket_raw) > 0 else {}
                w2 = wicket_raw[1] if len(wicket_raw) > 1 else {}
            else:
                w1 = wicket_raw or {}
                w2 = {}

            fielders = w1.get("fielders") or []

            delivery_rows.append({
                "match_id":         match_id,
                "innings":          i_num,
                "over":             int(parts[0]) if parts else None,
                "ball_in_over":     int(parts[1]) if len(parts) > 1 else None,
                "batting_team":     batting_team,
                "bowling_team":     bowling_team,
                "striker":          d.get("batsman"),
                "non_striker":      d.get("non_striker"),
                "bowler":           d.get("bowler"),
                "runs_off_bat":     runs.get("batsman", 0),
                "extras":           runs.get("extras", 0),
                "wides":            extras_dict.get("wides"),
                "noballs":          extras_dict.get("noballs"),
                "byes":             extras_dict.get("byes"),
                "legbyes":          extras_dict.get("legbyes"),
                "penalty":          extras_dict.get("penalty"),
                "wicket_type":      w1.get("kind"),
                "player_dismissed": w1.get("player_out"),
                "fielder":          " / ".join(str(f) for f in fielders) if fielders else None,
                "other_wicket_type":        w2.get("kind"),
                "other_player_dismissed":   w2.get("player_out"),
                "innings_target_overs":     innings_target_overs,
            })

    return info, player_rows, delivery_rows


_BBB_COLS = [
    "match_id", "competition", "match_type", "season", "season_year", "start_date",
    "venue", "city", "event", "match_number",
    "innings", "over", "ball_in_over",
    "batting_team", "bowling_team",
    "striker", "non_striker", "bowler",
    "runs_off_bat", "extras", "wides", "noballs", "byes", "legbyes", "penalty",
    "total_runs",
    "wicket_type", "player_dismissed", "fielder",
    "other_wicket_type", "other_player_dismissed",
    "legal_delivery", "ball_faced", "is_four", "is_six", "is_boundary", "is_wicket",
    "dot_ball", "batting_team_won",
    "toss_winner", "toss_decision",
    "umpire1", "umpire2", "reserve_umpire", "tv_umpire", "match_referee",
    "winner", "winner_runs", "winner_wickets", "outcome", "eliminator", "method",
    "striker_batting_hand", "non_striker_batting_hand", "bowler_bowling_type",
    # Batters
    "striker_batting_position", "non_striker_batting_position",
    "striker_runs_so_far", "striker_balls_faced_so_far",
    "non_striker_runs_so_far", "non_striker_balls_faced_so_far",
    "partnership_number", "partnership_balls", "partnership_runs",
    "partnership_boundary_runs", "partnership_dots",
    # Bowlers
    "bowler_spell_number", "bowler_balls_so_far", "bowler_wickets_so_far",
    "bowler_dots_so_far", "bowler_boundaries_conceded_so_far",
    "over_has_wicket", "bowler_position",
    # General
    "legal_balls_so_far", "legal_balls_remaining", "match_overs_reduced",
    "spin_balls_so_far", "pace_balls_so_far",
    "striker_id", "non_striker_id", "bowler_id", "delivery_number",
    "bowler_runs_conceded", "bowler_wickets", "bowler_runs_conceded_so_far",
]


def _run_yaml_pipeline(
    zip_path: Path,
    fallback_competition: str,
    players_df: pd.DataFrame,
    *,
    output_dir: Path,
    yaml_files: list[str] = None,
    shared_names: set[str] = None,
    strict: bool = False,
    override_path: Path,
) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """
    Parse all YAML files once, streaming deliveries directly to bbb_merged.csv
    to avoid holding millions of rows in memory.
    Returns (info_df, p11_df, rows_written).
    """
    try:
        from yaml import CSafeLoader as YAMLLoader
    except ImportError:
        from yaml import SafeLoader as YAMLLoader
    import yaml
    import csv as csv_mod
    registry_loader = getattr(yaml, "CBaseLoader", yaml.BaseLoader)

    if shared_names is None:
        usage = archive_player_usage(zip_path)
        shared_names = {name for name, identities in usage.items() if len(identities) > 1}
    player_labels = players_df.loc[~players_df["Player"].isin(shared_names)].set_index("Player")
    batting_map = player_labels["Batting Hand"].to_dict()
    bowling_map = player_labels["Bowling Type"].to_dict()
    overrides = load_style_overrides(override_path)
    batting_by_id = {
        player_id: BATTING_FILES[row["batting_code"]]
        for player_id, row in overrides.items() if row["batting_code"]
    }
    bowling_by_id = {
        player_id: BOWLING_FILES[row["bowling_code"]]
        for player_id, row in overrides.items() if row["bowling_code"]
    }

    match_infos: list[dict] = []
    all_players: list[dict] = []
    rows_written = 0


    out_path = output_dir / "bbb_merged.csv"

    with zipfile.ZipFile(zip_path) as z, \
         open(out_path, "w", newline="", encoding="utf-8") as csv_fh:

        writer = csv_mod.DictWriter(csv_fh, fieldnames=_BBB_COLS, extrasaction="ignore")
        writer.writeheader()

        def flush_over_buffer(buf: list[dict]) -> int:
            """Stamp over_has_wicket on a buffered over's rows and write them out."""
            if not buf:
                return 0
            has_wicket = 1 if any(r["wicket_type"] for r in buf) else 0
            for r in buf:
                r["over_has_wicket"] = has_wicket
                writer.writerow(r)
            return len(buf)

        if yaml_files is None:
            yaml_files = sorted(f for f in z.namelist() if f.endswith(".yaml"))
        total = len(yaml_files)

        for idx, fname in enumerate(yaml_files, 1):
            if idx % 2000 == 0:
                print(f"    … {idx:,}/{total:,} files parsed")
            match_id = fname.replace(".yaml", "")
            try:
                raw = z.read(fname).decode("utf-8", errors="replace")
                data = yaml.load(raw, Loader=YAMLLoader)
            except Exception as error:
                if strict:
                    raise ValueError(f"Could not parse {fname}") from error
                continue
            if not isinstance(data, dict):
                if strict:
                    raise ValueError(f"Unexpected match document in {fname}")
                continue
            people = ((data.get("info") or {}).get("registry") or {}).get("people") or {}
            if any(not isinstance(player_id, str) for player_id in people.values()):
                header, _, _ = raw.partition("\ninnings:")
                people = yaml.load(header, Loader=registry_loader)["info"]["registry"]["people"]

            info_dict, player_rows, delivery_rows = _parse_yaml_match(
                data, match_id, fallback_competition
            )
            match_infos.append(info_dict)
            all_players.extend(player_rows)

            # Per-match context fields (joined inline, no DataFrame merge needed)
            winner      = info_dict.get("winner")
            start_date  = info_dict.get("date")
            try:
                season_year = int(str(start_date)[:4]) if start_date else None
            except (ValueError, TypeError):
                season_year = None

            ctx = {
                "competition":   info_dict.get("competition"),
                "match_type":    info_dict.get("match_type"),
                "season":        info_dict.get("season"),
                "season_year":   season_year,
                "start_date":    start_date,
                "venue":         info_dict.get("venue"),
                "city":          info_dict.get("city"),
                "event":         info_dict.get("event"),
                "match_number":  info_dict.get("match_number"),
                "toss_winner":   info_dict.get("toss_winner"),
                "toss_decision": info_dict.get("toss_decision"),
                "umpire1":       info_dict.get("umpire1"),
                "umpire2":       info_dict.get("umpire2"),
                "reserve_umpire":  info_dict.get("reserve_umpire"),
                "tv_umpire":       info_dict.get("tv_umpire"),
                "match_referee":   info_dict.get("match_referee"),
                "winner":          winner,
                "winner_runs":     info_dict.get("winner_runs"),
                "winner_wickets":  info_dict.get("winner_wickets"),
                "outcome":         info_dict.get("outcome"),
                "eliminator":      info_dict.get("eliminator"),
                "method":          info_dict.get("method"),
                "match_overs_reduced": 1 if info_dict.get("method") in ("D/L", "VJD") else 0,
            }

            match_type        = info_dict.get("match_type")
            balls_per_over    = info_dict.get("balls_per_over") or 6
            nominal_match_overs = (data.get("info") or {}).get("overs")

            # ── Per-innings running state (reset whenever `innings` changes) ────
            current_innings   = None
            delivery_number   = 0
            current_over_num  = None
            current_bowling_stint = None   # (over_num, bowler) tuple
            current_over_spell    = None
            over_buffer       = []

            batting_pos       = {}
            next_batting_pos  = 1
            current_pair      = None
            partnership_number = 0
            p_balls = p_runs = p_boundary_runs = p_dots = 0
            batter_runs       = {}
            batter_balls      = {}

            bowler_pos          = {}
            next_bowler_pos     = 1
            last_over_by_bowler = {}
            spell_by_bowler     = {}
            bowler_balls        = {}
            bowler_wickets      = {}
            bowler_runs         = {}
            bowler_dots         = {}
            bowler_boundaries   = {}

            legal_balls_so_far   = 0
            spin_balls_so_far    = 0
            pace_balls_so_far    = 0
            allotted_legal_balls = None

            for d in delivery_rows:
                innings_num = d.get("innings")

                if innings_num != current_innings:
                    rows_written += flush_over_buffer(over_buffer)
                    over_buffer = []
                    current_innings   = innings_num
                    delivery_number   = 0
                    current_over_num  = None
                    current_bowling_stint = None
                    current_over_spell    = None

                    batting_pos        = {}
                    next_batting_pos   = 1
                    current_pair       = None
                    partnership_number = 0
                    p_balls = p_runs = p_boundary_runs = p_dots = 0
                    batter_runs        = {}
                    batter_balls       = {}

                    bowler_pos          = {}
                    next_bowler_pos     = 1
                    last_over_by_bowler = {}
                    spell_by_bowler     = {}
                    bowler_balls        = {}
                    bowler_wickets      = {}
                    bowler_runs         = {}
                    bowler_dots         = {}
                    bowler_boundaries   = {}

                    legal_balls_so_far = 0
                    spin_balls_so_far  = 0
                    pace_balls_so_far  = 0

                    if match_type in TEST_MATCH_TYPES:
                        allotted_legal_balls = None
                    else:
                        innings_overs = (
                            d.get("innings_target_overs")
                            or nominal_match_overs
                            or NOMINAL_OVERS_BY_MATCH_TYPE.get(match_type)
                        )
                        allotted_legal_balls = (
                            innings_overs * balls_per_over if innings_overs is not None else None
                        )

                delivery_number += 1
                over_num = d.get("over")
                bowler   = d.get("bowler")

                if over_num != current_over_num:
                    rows_written += flush_over_buffer(over_buffer)
                    over_buffer = []
                    current_over_num = over_num

                stint = (over_num, bowler)
                if stint != current_bowling_stint:
                    current_bowling_stint = stint
                    if bowler not in last_over_by_bowler:
                        spell = 1
                    elif (
                        over_num is not None
                        and last_over_by_bowler[bowler] is not None
                        and over_num - last_over_by_bowler[bowler] == 2
                    ):
                        spell = spell_by_bowler[bowler]
                    else:
                        spell = spell_by_bowler.get(bowler, 0) + 1
                    last_over_by_bowler[bowler] = over_num
                    spell_by_bowler[bowler]     = spell
                    current_over_spell = spell

                    if bowler not in bowler_pos:
                        bowler_pos[bowler] = next_bowler_pos
                        next_bowler_pos += 1

                runs_off_bat = d.get("runs_off_bat") or 0
                extras       = d.get("extras") or 0
                wides        = d.get("wides")
                noballs      = d.get("noballs")
                wicket_type  = d.get("wicket_type")
                batting_team = d.get("batting_team")
                striker      = d.get("striker")
                non_striker  = d.get("non_striker")

                no_wide   = wides   is None or wides   == 0
                no_noball = noballs is None or noballs == 0
                legal        = 1 if (no_wide and no_noball) else 0
                ball_faced   = 1 if no_wide else 0
                is_four      = 1 if runs_off_bat == 4 else 0
                is_six       = 1 if runs_off_bat == 6 else 0
                is_boundary  = 1 if runs_off_bat in (4, 6) else 0
                is_wicket    = 1 if wicket_type else 0
                dot_ball     = 1 if (runs_off_bat == 0 and extras == 0 and legal) else 0
                total_runs   = runs_off_bat + extras

                # ── Batting position ─────────────────────────────────────────
                if striker not in batting_pos:
                    batting_pos[striker] = next_batting_pos
                    next_batting_pos += 1
                if non_striker not in batting_pos:
                    batting_pos[non_striker] = next_batting_pos
                    next_batting_pos += 1

                # ── Partnership (exclusive "so far", reset when the pair changes) ─
                pair = frozenset((striker, non_striker))
                if pair != current_pair:
                    current_pair = pair
                    partnership_number += 1
                    p_balls = p_runs = p_boundary_runs = p_dots = 0
                out_partnership_balls         = p_balls
                out_partnership_runs          = p_runs
                out_partnership_boundary_runs = p_boundary_runs
                out_partnership_dots          = p_dots
                p_balls         += legal
                p_runs          += total_runs
                p_boundary_runs += runs_off_bat if is_boundary else 0
                p_dots          += dot_ball

                # ── Batter cumulative (exclusive) ────────────────────────────
                out_striker_runs_so_far     = batter_runs.get(striker, 0)
                out_striker_balls_so_far    = batter_balls.get(striker, 0)
                out_non_striker_runs_so_far  = batter_runs.get(non_striker, 0)
                out_non_striker_balls_so_far = batter_balls.get(non_striker, 0)
                batter_runs[striker]  = batter_runs.get(striker, 0) + runs_off_bat
                batter_balls[striker] = batter_balls.get(striker, 0) + ball_faced

                # ── Bowler cumulative (exclusive) ────────────────────────────
                out_bowler_balls_so_far      = bowler_balls.get(bowler, 0)
                out_bowler_wickets_so_far    = bowler_wickets.get(bowler, 0)
                out_bowler_dots_so_far       = bowler_dots.get(bowler, 0)
                out_bowler_boundaries_so_far = bowler_boundaries.get(bowler, 0)
                bowler_balls[bowler]      = bowler_balls.get(bowler, 0) + legal
                wickets_this_ball = credited_wickets(
                    wicket_type, d.get("other_wicket_type")
                )
                bowler_wickets[bowler] = out_bowler_wickets_so_far + wickets_this_ball
                conceded = runs_off_bat + (wides or 0) + (noballs or 0)
                prior_runs = bowler_runs.get(bowler, 0)
                bowler_runs[bowler] = prior_runs + conceded
                bowler_dots[bowler]       = bowler_dots.get(bowler, 0) + dot_ball
                bowler_boundaries[bowler] = bowler_boundaries.get(bowler, 0) + is_boundary

                # ── Legal balls so far / remaining (exclusive) ───────────────
                out_legal_balls_so_far = legal_balls_so_far
                out_legal_balls_remaining = (
                    None if allotted_legal_balls is None
                    else allotted_legal_balls - legal_balls_so_far
                )
                legal_balls_so_far += legal

                # ── Spin / pace balls so far (exclusive) ─────────────────────
                out_spin_balls_so_far = spin_balls_so_far
                out_pace_balls_so_far = pace_balls_so_far
                striker_id = people.get(striker)
                non_striker_id = people.get(non_striker)
                bowler_id = people.get(bowler)
                bowler_type = bowling_by_id.get(bowler_id, bowling_map.get(bowler))
                if bowler_type in SPIN_BOWLING_TYPES:
                    spin_balls_so_far += legal
                elif bowler_type in PACE_BOWLING_TYPES:
                    pace_balls_so_far += legal

                over_buffer.append({
                    "match_id":    match_id,
                    **ctx,
                    "innings":     innings_num,
                    "over":        over_num,
                    "ball_in_over": d.get("ball_in_over"),
                    "batting_team": batting_team,
                    "bowling_team": d.get("bowling_team"),
                    "striker":      striker,
                    "non_striker":  non_striker,
                    "bowler":       bowler,
                    "runs_off_bat": runs_off_bat,
                    "extras":       extras,
                    "wides":        wides,
                    "noballs":      noballs,
                    "byes":         d.get("byes"),
                    "legbyes":      d.get("legbyes"),
                    "penalty":      d.get("penalty"),
                    "total_runs":   total_runs,
                    "wicket_type":         wicket_type,
                    "player_dismissed":    d.get("player_dismissed"),
                    "fielder":             d.get("fielder"),
                    "other_wicket_type":        d.get("other_wicket_type"),
                    "other_player_dismissed":   d.get("other_player_dismissed"),
                    "legal_delivery": legal,
                    "ball_faced":     ball_faced,
                    "is_four":        is_four,
                    "is_six":         is_six,
                    "is_boundary":    is_boundary,
                    "is_wicket":      is_wicket,
                    "dot_ball":       dot_ball,
                    "batting_team_won": 1 if batting_team == winner else 0,
                    "striker_batting_hand":     batting_by_id.get(striker_id, batting_map.get(striker)),
                    "non_striker_batting_hand": batting_by_id.get(non_striker_id, batting_map.get(non_striker)),
                    "bowler_bowling_type":      bowler_type,
                    "striker_id":              striker_id,
                    "non_striker_id":          non_striker_id,
                    "bowler_id":               bowler_id,
                    "delivery_number":         delivery_number,
                    "striker_batting_position":     batting_pos[striker],
                    "non_striker_batting_position": batting_pos[non_striker],
                    "striker_runs_so_far":          out_striker_runs_so_far,
                    "striker_balls_faced_so_far":   out_striker_balls_so_far,
                    "non_striker_runs_so_far":      out_non_striker_runs_so_far,
                    "non_striker_balls_faced_so_far": out_non_striker_balls_so_far,
                    "partnership_number":         partnership_number,
                    "partnership_balls":          out_partnership_balls,
                    "partnership_runs":           out_partnership_runs,
                    "partnership_boundary_runs":  out_partnership_boundary_runs,
                    "partnership_dots":           out_partnership_dots,
                    "bowler_spell_number":        current_over_spell,
                    "bowler_balls_so_far":        out_bowler_balls_so_far,
                    "bowler_runs_conceded": conceded,
                    "bowler_wickets": wickets_this_ball,
                    "bowler_runs_conceded_so_far": prior_runs,
                    "bowler_wickets_so_far":      out_bowler_wickets_so_far,
                    "bowler_dots_so_far":         out_bowler_dots_so_far,
                    "bowler_boundaries_conceded_so_far": out_bowler_boundaries_so_far,
                    "bowler_position":            bowler_pos[bowler],
                    "legal_balls_so_far":         out_legal_balls_so_far,
                    "legal_balls_remaining":      out_legal_balls_remaining,
                    "spin_balls_so_far":          out_spin_balls_so_far,
                    "pace_balls_so_far":          out_pace_balls_so_far,
                })

            rows_written += flush_over_buffer(over_buffer)

    size_mb = out_path.stat().st_size / 1024 / 1024
    print(f"  {rows_written:,} deliveries, {len(_BBB_COLS)} columns  →  {out_path.name}  ({size_mb:.1f} MB)")

    # ── all_match_info.csv ────────────────────────────────────────────────────
    info_df = pd.DataFrame(match_infos)
    for col in INFO_COL_ORDER:
        if col not in info_df.columns:
            info_df[col] = None
    info_df = info_df[INFO_COL_ORDER]
    info_df = info_df.sort_values("match_id").reset_index(drop=True)

    info_path = output_dir / "all_match_info.csv"
    info_df.to_csv(info_path, index=False)
    print(f"  {len(info_df):,} matches          →  {info_path.name}")

    # ── all_playing_11s.csv ───────────────────────────────────────────────────
    p11_df = pd.DataFrame(all_players, columns=["match_id", "team", "player"])
    p11_df = p11_df.sort_values(["match_id", "team"]).reset_index(drop=True)

    p11_path = output_dir / "all_playing_11s.csv"
    p11_df.to_csv(p11_path, index=False)
    print(f"  {len(p11_df):,} player-match rows  →  {p11_path.name}")

    return info_df, p11_df, rows_written
