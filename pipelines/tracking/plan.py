"""Optional match-level candidates only. No provider delivery joins."""


def link(db, cricket):
    db.execute("attach '" + str(cricket).replace("'","''") + "' as cricket (read_only)")
    db.execute("""
    CREATE TEMP VIEW fixture_candidates AS
    WITH scores AS (
        SELECT match_id, count(*) FILTER (WHERE innings=1) first_n,
               count(*) FILTER (WHERE innings=2) second_n,
               count(*) FILTER (WHERE innings>2) extra_n
        FROM cricket.deliveries WHERE start_date >= '2022-01-01' GROUP BY match_id
    ), tracked AS (
        SELECT match_id, count(*) FILTER (WHERE innings=1) first_n,
               count(*) FILTER (WHERE innings=2) second_n
        FROM balls GROUP BY match_id
    ), candidates AS (
        SELECT f.match_id AS tracking_match_id,m.match_id AS cricsheet_id, f.played,
               m.team1,m.team2,s.extra_n,
               count(*) OVER (PARTITION BY f.match_id) forward_matches,
               count(*) OVER (PARTITION BY m.match_id) reverse_matches
        FROM fixtures f JOIN tracked t ON t.match_id=f.match_id
        JOIN cricket.matches m ON m.date::date=f.played
        JOIN scores s ON s.match_id=m.match_id AND t.first_n=s.first_n AND t.second_n=s.second_n
        LEFT JOIN cricket.match_events e ON e.match_id=m.match_id
        WHERE (f.season_slug LIKE 'ipl-%' AND m.competition='IPL')
           OR (f.season_slug LIKE 't20-world-cup-%' AND e.event_name='ICC Men''s T20 World Cup')
           OR (f.season_slug LIKE 't20i-%' AND m.competition IN ('International T20','International IT20'))
    )
    SELECT * FROM candidates WHERE forward_matches=1 AND reverse_matches=1
    """)


def plan(db, team, until, months=6):
    if not team.strip() or not 1 <= months <= 120:
        raise ValueError("Supply a team and a range of 1–120 months")
    return db.execute("""
        SELECT m.date, m.match_id, m.team1,m.team2, c.tracking_match_id,
               IF(c.tracking_match_id IS NULL,'check local coverage','cached candidate') AS status
        FROM cricket.matches m LEFT JOIN fixture_candidates c ON m.match_id=c.cricsheet_id
        WHERE m.competition IN ('International T20','International IT20')
          AND ? IN (m.team1,m.team2)
          AND m.date::date BETWEEN ?::date - ? * INTERVAL '1 month' AND ?::date
        ORDER BY m.date,m.match_id
    """,[team,until,months,until]).fetchall()
