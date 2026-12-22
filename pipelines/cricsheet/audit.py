"""Regression checks for the fixed 2026-12-22 snapshot, using DuckDB 1.4.5."""
import json

from pipelines.ingest import ROOT, digest

STYLES = ("striker_batting_hand", "non_striker_batting_hand", "bowler_bowling_type")
TOTALS = """
SELECT match_id, innings, count(*), sum(legal_delivery), sum(total_runs),
       sum(runs_off_bat), sum(extras), count(wicket_type), count(other_wicket_type)
FROM deliveries GROUP BY match_id, innings ORDER BY match_id, innings
"""


def signatures(db):
    """Fingerprint all columns independently of row order and worker count."""
    tables = json.loads((ROOT / "config/cricsheet.json").read_text())["rows"]
    result = {}
    for name in tables:
        projection = "*"
        if name == "deliveries":
            replacements = ", ".join(f"NULLIF({x}, 'nan') AS {x}" for x in STYLES)
            projection += (" EXCLUDE (bowler_wickets_so_far, bowler_runs_conceded, "
                           "bowler_wickets, bowler_runs_conceded_so_far)"
                           f" REPLACE ({replacements})")
            key = "deliveries_without_bowler_wickets_so_far"
        else:
            key = name
        query = f"""
            SELECT count(*), bit_xor(hash(t)), sum(hash(t)::HUGEINT)
            FROM (SELECT {projection} FROM {name}) t
        """
        result[key] = [str(x) for x in db.execute(query).fetchone()]
    totals = db.execute(TOTALS).fetchall()
    result["innings"] = len(totals)
    result["totals_sha256"] = digest(totals)
    return result


def check_snapshot(db):
    expected = json.loads((ROOT / "config/cricsheet_checks.json").read_text())
    actual = signatures(db)
    differences = [k for k in expected if expected[k] != actual.get(k)]
    if differences:
        raise ValueError(f"Baseline differs for {differences}")
    check_bowling(db)
    return actual


def check_bowling(db):
    """Reconcile runs from team totals and compute both pre-delivery counters by ID."""
    wrong = db.execute("""
        WITH scoring AS (
            SELECT match_id, innings, bowler_id, delivery_number,
                   bowler_runs_conceded, bowler_wickets,
                   bowler_runs_conceded_so_far, bowler_wickets_so_far,
                   total_runs - coalesce(byes,0) - coalesce(legbyes,0)
                              - coalesce(penalty,0) AS runs,
                   CASE WHEN wicket_type IN
                       ('bowled','caught','caught and bowled','lbw','stumped','hit wicket')
                       THEN 1 ELSE 0 END
                 + CASE WHEN other_wicket_type IN
                       ('bowled','caught','caught and bowled','lbw','stumped','hit wicket')
                       THEN 1 ELSE 0 END AS wickets
            FROM deliveries
        ), checked AS (
            SELECT *, coalesce(sum(runs) OVER prior_balls,0) AS prior_runs,
                      coalesce(sum(wickets) OVER prior_balls,0) AS prior_wickets
            FROM scoring
            WINDOW prior_balls AS (
                PARTITION BY match_id, innings, bowler_id
                ORDER BY delivery_number ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
            )
        )
        SELECT count(*) FROM checked
        WHERE bowler_runs_conceded IS DISTINCT FROM runs
           OR bowler_wickets IS DISTINCT FROM wickets
           OR bowler_runs_conceded_so_far IS DISTINCT FROM prior_runs
           OR bowler_wickets_so_far IS DISTINCT FROM prior_wickets
    """).fetchone()[0]
    if wrong:
        raise ValueError(f"Incorrect bowler accounting on {wrong} deliveries")
