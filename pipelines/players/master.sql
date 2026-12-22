CREATE UNIQUE INDEX master_id ON player_master(cricbench_player_id);
CREATE UNIQUE INDEX source_id ON player_master(cricsheet_id);
CREATE UNIQUE INDEX provider_key ON provider_ids(provider, external_id);

CREATE MACRO age_on(dob, as_of) AS
    CASE WHEN as_of::DATE >= dob::DATE THEN date_part('year', age(as_of::DATE, dob::DATE)) END;
CREATE VIEW players_today AS
    SELECT *, age_on(birth_date,current_date) AS age_years FROM player_master;

CREATE TABLE player_aliases AS
    SELECT m.cricbench_player_id, i.player AS alias, i.match_count
    FROM cricket.player_identities i JOIN player_master m ON i.player_id=m.cricsheet_id;
CREATE VIEW ambiguous_aliases AS
    SELECT alias, count(DISTINCT cricbench_player_id) AS players
    FROM player_aliases GROUP BY alias HAVING count(DISTINCT cricbench_player_id)>1;

CREATE TABLE appearances AS
    SELECT p.cricbench_player_id, l.match_id, l.team, l.alias, m.date::DATE AS played,
           m.competition AS source_competition, coalesce(n.label,m.competition) AS competition,
           coalesce(m.season, year(m.date::DATE)::VARCHAR) AS season,
           n.label IN ('T20I','ODI','Test') AS international,
           n.label IN (FROM leagues) AS league_priority,
           n.label IN ('T20I','ODI','Test') AND m.team1 IN (FROM nations)
               AND m.team2 IN (FROM nations) AS major_fixture
    FROM lineup l JOIN cricket.matches m USING(match_id)
    JOIN player_master p ON p.cricsheet_id=l.player_id
    LEFT JOIN names n ON n.raw=m.competition;
CREATE TABLE international_history AS
    SELECT cricbench_player_id, team, competition, min(played) AS first_seen,
           max(played) AS last_seen, count(DISTINCT match_id) AS matches
    FROM appearances WHERE international GROUP BY ALL;
CREATE TABLE follow_up AS
    SELECT cricbench_player_id, coalesce(bool_or(league_priority),false) AS priority_league,
           coalesce(bool_or(major_fixture),false) AS priority_fixture,
           coalesce(bool_or(international AND team IN (FROM nations)),false) AS priority_country,
           priority_league OR priority_fixture OR priority_country AS high_priority
    FROM appearances GROUP BY cricbench_player_id;

CREATE VIEW missing_fields AS
    SELECT g.*, p.display_name,p.cricsheet_id,f.high_priority
    FROM gaps g JOIN player_master p USING(cricbench_player_id)
    JOIN follow_up f USING(cricbench_player_id);
CREATE VIEW coverage AS
    SELECT field, count(*) AS players, count(value) AS known, count(*)-count(value) AS missing
    FROM (SELECT cricbench_player_id,field,value FROM field_provenance
          UNION ALL SELECT cricbench_player_id,field,NULL FROM gaps)
    GROUP BY field;
CREATE TABLE competition_coverage AS
    SELECT competition, season, count(*) AS players, count(full_name) AS full_name_known,
           count(batting_hand) AS batting_known, count(bowling_arm) AS arm_known,
           count(bowling_style) AS style_known, count(country) AS country_known,
           count(birth_date) AS dob_known, count(playing_role) AS role_known
    FROM (SELECT DISTINCT cricbench_player_id, competition, season FROM appearances)
    JOIN player_master USING(cricbench_player_id) GROUP BY ALL;
CREATE TABLE exposure AS
    WITH fixtures AS (SELECT DISTINCT match_id, competition, season FROM appearances),
    pairs AS (
        SELECT match_id,striker_id,bowler_id,count(*) AS deliveries
        FROM cricket.deliveries GROUP BY ALL
    )
    SELECT competition, season, sum(deliveries) AS deliveries,
           sum(if(s.batting_hand IS NULL,0,deliveries)) AS hand_known,
           sum(if(b.bowling_style IS NULL,0,deliveries)) AS bowling_known,
           sum(if(b.bowling_arm IS NULL,0,deliveries)) AS arm_known
    FROM pairs JOIN fixtures USING(match_id)
    LEFT JOIN player_master s ON striker_id=s.cricsheet_id
    LEFT JOIN player_master b ON bowler_id=b.cricsheet_id GROUP BY ALL;

-- Season and rule specific determinations require future evidence.
CREATE TABLE eligibility (
    cricbench_player_id VARCHAR, competition VARCHAR, season VARCHAR,
    effective_date DATE, classification VARCHAR, source VARCHAR,
    PRIMARY KEY(cricbench_player_id,competition,season,effective_date)
);
CREATE VIEW missing_by_competition AS
    SELECT DISTINCT a.competition, a.season, g.*
    FROM missing_fields g JOIN appearances a USING(cricbench_player_id);
CREATE VIEW international_as_of AS SELECT * FROM appearances WHERE international;

CREATE TABLE priority_coverage AS
    SELECT f.high_priority, count(*) AS players, count(batting_hand) AS batting_known,
           count(bowling_arm) AS arm_known, count(bowling_style) AS bowling_known,
           count(country) AS country_known, count(birth_date) AS dob_known,
           count(playing_role) AS role_known
    FROM player_master JOIN follow_up f USING(cricbench_player_id)
    GROUP BY f.high_priority;
