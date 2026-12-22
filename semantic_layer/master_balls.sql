-- Profile styles represent bowlers, not the observed variation of each ball.
CREATE TEMP VIEW classified_balls AS
SELECT d.* REPLACE (
    CASE WHEN b.evidence IS NULL THEN d.analysis_bowling_type ELSE b.subtype END AS analysis_bowling_type,
    CASE WHEN b.evidence IS NULL THEN d.bowling_group ELSE b.family END AS bowling_group,
    coalesce(b.evidence,d.bowling_group_source) AS bowling_group_source
), b.arm AS analysis_bowling_arm
FROM recorded_balls d LEFT JOIN bowling_profiles b ON b.player_id=d.bowler_id;

-- delivery_number is verified contiguous and one-based within each innings.
-- Compute both counters once per session, keeping ordinary filters inexpensive.
CREATE TEMP TABLE bowling_progress AS
SELECT match_id, innings, list(p ORDER BY delivery_number) AS pace,
       list(s ORDER BY delivery_number) AS spin
FROM (
    SELECT match_id, innings, delivery_number,
        (countif(legal_delivery=1 AND bowling_group='pace') OVER prev)::integer AS p,
        (countif(legal_delivery=1 AND bowling_group='spin') OVER prev)::integer AS s
    FROM classified_balls
    WINDOW prev AS (PARTITION BY match_id,innings ORDER BY delivery_number
                    ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
) GROUP BY match_id,innings;

CREATE TEMP VIEW all_balls AS
SELECT d.* REPLACE (
    coalesce(c.pace[d.delivery_number],0) AS pace_balls_so_far,
    coalesce(c.spin[d.delivery_number],0) AS spin_balls_so_far
), d.pace_balls_so_far AS recorded_pace_balls_so_far, d.spin_balls_so_far AS recorded_spin_balls_so_far
FROM classified_balls d JOIN bowling_progress c USING(match_id,innings);
