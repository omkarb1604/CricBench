-- Aggregate raw counts first. The default unit for economy is six legal balls.
CREATE TEMP MACRO ratio(n,d) AS (n / nullif(d,0));
CREATE TEMP MACRO pct(n,d) AS (100.0 * ratio(n,d));
CREATE TEMP MACRO economy(r,b,unit_size := 6) AS (unit_size * ratio(r,b));
CREATE TEMP MACRO bowling_average(r,w) AS ratio(r,w);
CREATE TEMP MACRO bowling_strike_rate(b,w) AS ratio(b,w);
CREATE TEMP MACRO batting_average(r,outs) AS ratio(r,outs);
CREATE TEMP MACRO batting_strike_rate(r,b) AS pct(r,b);
CREATE TEMP MACRO run_rate(r,b,unit_size := 6) AS (unit_size * ratio(r,b));
CREATE TEMP MACRO credited(kind) AS coalesce(kind IN
    ('bowled','caught','caught and bowled','lbw','stumped','hit wicket'),false);
CREATE TEMP MACRO counts_as_out(kind) AS coalesce(credited(kind) OR kind IN
    ('run out','timed out','retired out','handled the ball','obstructing the field',
     'hit the ball twice'),false);
CREATE TEMP MACRO charged(bat,wd,nb) AS (bat+coalesce(wd,0)+coalesce(nb,0));
CREATE TEMP MACRO t20_phase(fmt,league,ov,reduced) AS
    CASE WHEN fmt IN ('T20','IT20') AND league <> 'The Hundred'
              AND reduced=0 AND ov BETWEEN 0 AND 19
         THEN CASE WHEN ov<6 THEN 'powerplay' WHEN ov<16 THEN 'middle' ELSE 'death' END END;
CREATE TEMP MACRO bowling_family(style) AS
    CASE WHEN style IN ('Right Arm Leg Spin','Left Arm Orthodox',
                        'Right Arm Off Spin','Left Arm Chinaman') THEN 'spin'
         WHEN style IN ('Right Arm Fast Medium','Left Arm Fast Medium','Right Arm Medium Fast','Right Arm Medium') THEN 'pace'
         ELSE 'unknown' END;

-- Reviewed IPL styles take precedence within a family. A profile classification is not a ball-tracking observation.
CREATE TEMP VIEW alias_families AS
SELECT player_id,min(bowling_family(bowling_type)) AS family
FROM player_identities WHERE bowling_type IS NOT NULL
GROUP BY player_id HAVING count(distinct bowling_family(bowling_type))=1
    AND min(bowling_family(bowling_type))<>'unknown';

CREATE TEMP VIEW ipl_families AS
SELECT player_id,style,bowling_family(style) AS family,'IPL review: ' || player AS evidence
FROM (VALUES
    ('21d4e29b','Right Arm Medium Fast','Navdeep Saini'),
    ('26989d80','Right Arm Medium','Shashank Singh'),
    ('85ec8e33','Right Arm Off Spin','Shreyas Iyer'),
    ('752f7486','Right Arm Leg Spin','Ishan Kishan'),
    ('d2c2b2d5','Right Arm Off Spin','Sachin Tendulkar')
) t(player_id,style,player);

CREATE TEMP VIEW all_balls AS
SELECT d.*, coalesce(a.canonical,d.competition) AS league,
       coalesce(i.style,d.bowler_bowling_type) AS analysis_bowling_type,
       bowling_family(d.bowler_bowling_type) AS recorded_bowling_group,
       coalesce(nullif(bowling_family(d.bowler_bowling_type),'unknown'),
                i.family,f.family,'unknown') AS bowling_group,
       CASE WHEN i.family IS NOT NULL THEN i.evidence
            WHEN bowling_family(d.bowler_bowling_type)<>'unknown' THEN 'delivery'
            WHEN f.family IS NOT NULL THEN 'same Cricsheet ID' END AS bowling_group_source,
       d.match_type IN ('T20','IT20','ODI','ODM') AND d.innings>2 AS is_super_over
FROM deliveries d LEFT JOIN competition_names a ON d.competition=a.source_name
LEFT JOIN ipl_families i ON d.competition='IPL' AND d.bowler_id=i.player_id
    AND bowling_family(d.bowler_bowling_type) IN ('unknown',i.family)
LEFT JOIN alias_families f ON d.bowler_id=f.player_id;

CREATE TEMP VIEW regulation_balls AS
SELECT *, CASE WHEN legal_balls_so_far+legal_balls_remaining=120
       THEN t20_phase(match_type,league,"over",match_overs_reduced) END AS phase
FROM all_balls WHERE NOT is_super_over;

-- Never join these rows to scoring aggregates without first reducing to the same grain.
CREATE TEMP VIEW dismissals AS
WITH events AS (
    SELECT match_id,innings,delivery_number,batting_team,striker,non_striker,
           striker_id,non_striker_id,
           unnest([1,2]) AS slot, unnest([wicket_type,other_wicket_type]) AS kind,
           unnest([player_dismissed,other_player_dismissed]) AS dismissed
    FROM regulation_balls WHERE wicket_type IS NOT NULL OR other_wicket_type IS NOT NULL
), registry(match_key,alias,verified_id) AS (
    -- Exact info.registry.people entries from the two source YAML files.
    VALUES ('1208093','Sunzamul Islam','0f348f58'), ('1384429','AD Mathews','896d78ad')
)
SELECT match_id,innings,delivery_number,batting_team,slot,kind,dismissed,
       CASE dismissed WHEN striker THEN striker_id WHEN non_striker THEN non_striker_id ELSE verified_id END AS batter_id,
       counts_as_out(kind) AS is_out,credited(kind) AS bowler_credit
FROM events LEFT JOIN registry ON match_id=match_key AND dismissed=alias
WHERE kind IS NOT NULL;

CREATE TEMP VIEW batting_innings AS
WITH runs AS (
    SELECT match_id,innings,striker_id AS batter_id,sum(runs_off_bat) AS runs,
           sum(ball_faced) AS balls,sum(is_boundary) AS boundaries
    FROM regulation_balls WHERE striker_id IS NOT NULL GROUP BY ALL
), outs AS (
    SELECT match_id,innings,batter_id,count(*) AS outs
    FROM dismissals WHERE is_out AND batter_id IS NOT NULL GROUP BY ALL
)
SELECT match_id,innings,batter_id,coalesce(runs,0) AS runs,coalesce(balls,0) AS balls,
       coalesce(boundaries,0) AS boundaries,coalesce(outs,0) AS outs
FROM runs FULL JOIN outs USING(match_id,innings,batter_id);

CREATE TEMP VIEW bowling_innings AS
SELECT match_id,innings,bowler_id,sum(legal_delivery) AS balls,
       sum(bowler_runs_conceded) AS runs,sum(bowler_wickets) AS wickets,
       sum(dot_ball) AS dots,sum(is_boundary) AS boundaries
FROM regulation_balls GROUP BY ALL;
