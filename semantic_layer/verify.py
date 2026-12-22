"""Reconcile the semantic views against the installed Cricsheet delivery facts."""
from . import connect


def verify(db):
    rows, extra, invalid = db.execute("""
        select count(*),countif(is_super_over),countif(
            charged(runs_off_bat,wides,noballs) is distinct from bowler_runs_conceded
            or credited(wicket_type)::int + credited(other_wicket_type)::int
               is distinct from bowler_wickets
            or (coalesce(wides,0)=0)::int is distinct from ball_faced
            or (coalesce(wides,0)=0 and coalesce(noballs,0)=0)::int
               is distinct from legal_delivery
            or (total_runs=0 and legal_delivery=1)::int is distinct from dot_ball
        ) from all_balls
    """).fetchone()
    if invalid or rows != db.execute("select count(*) from deliveries").fetchone()[0]:
        raise ValueError(f"Delivery reconciliation failed, {invalid} invalid rows")
    expected = db.execute("""
        select count(*),sum(runs_off_bat),sum(ball_faced),
               sum(counts_as_out(wicket_type)::int+counts_as_out(other_wicket_type)::int),
               sum(total_runs-coalesce(byes,0)-coalesce(legbyes,0)-coalesce(penalty,0)),
               sum(legal_delivery),sum(bowler_wickets) from regulation_balls
    """).fetchone()
    actual = db.execute("""
        select (select count(*) from regulation_balls), b.*, w.* from
          (select sum(runs),sum(balls),sum(outs) from batting_innings) b cross join
          (select sum(runs),sum(balls),sum(wickets) from bowling_innings) w
    """).fetchone()
    if expected != actual or actual[0] != rows-extra:
        raise ValueError(f"Innings mismatch {expected} vs {actual}")
    unresolved = db.execute("""
        select count(*) from dismissals where batter_id is null or
            (not is_out and kind not in ('retired hurt','retired not out'))
    """).fetchone()[0]
    if unresolved:
        raise ValueError(f"Review {unresolved} dismissal identities or types")
    return dict(deliveries=rows,super_over_deliveries=extra,outs=actual[3],wickets=actual[6])


if __name__ == "__main__":
    with connect() as db:
        print(verify(db))
