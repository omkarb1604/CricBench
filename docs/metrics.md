# Cricket metrics

Use one read-only session for an analysis. The definitions in [metrics.sql](../semantic_layer/metrics.sql) are temporary and leave source databases unchanged.

```python
from semantic_layer import connect, resolve_player

with connect() as db:
    print(db.sql("""
        SELECT innings, count(DISTINCT match_id) AS matches,
               sum(legal_delivery) AS balls, sum(bowler_runs_conceded) AS runs,
               sum(bowler_wickets) AS wickets,
               economy(sum(bowler_runs_conceded),sum(legal_delivery)) AS economy_rate,
               bowling_strike_rate(sum(legal_delivery),sum(bowler_wickets)) AS strike_rate
        FROM regulation_balls
        WHERE league='IPL' AND season_year BETWEEN 2022 AND 2026
          AND venue='Wankhede Stadium, Mumbai' AND bowling_group='spin'
        GROUP BY innings ORDER BY innings
    """).fetchall())
```

Use connect(with_players=True) for a matching Player Master. Join by Cricsheet ID. resolve_player(db, alias, team) accepts an optional exact team and requires one unique ID. Inspect player_identities before resolving ambiguous names. Keep franchise renames separate unless requested. Check venue spellings in matches. Use match_events for tournament editions and check cardinality before joining. The league column applies config/competition_aliases.json and preserves unmapped labels.

## Which rows to use

- all_balls includes tiebreaks. regulation_balls excludes innings after two in T20, IT20, ODI and ODM and retains Test and MDM innings. The phase field uses zero-based overs 0–5, 6–15 and 16–19 for powerplay, middle and death. These are analytical bands for nominal 120-ball T20 and IT20 innings. The Hundred, flagged reductions and other allocations have NULL phase. A chase finishing early keeps its original bands. Source allocations can be nominal when the target is unavailable.
- bowling_group prefers the recorded delivery style. For a missing family it checks reviewed IPL player IDs and then looks for agreement among known styles on the same Cricsheet ID. An ambiguous name cannot transfer a label between IDs. Inspect bowling_group_source and report unknown coverage. recorded_bowling_group preserves the original family and bowler_bowling_type preserves the original subtype. Frozen spin_balls_so_far and pace_balls_so_far still reflect the parser labels. For corrected counters sum legal_delivery by bowling_group in delivery_number order up to the previous delivery. For newer profile data use the Player Master explicitly and label the difference. Group spells by match, innings, bowler_id and bowler_spell_number. Use striker_batting_position for entry order and striker_balls_faced_so_far for first-N faced balls. Counters ending in _so_far exclude the current ball.
- bowling_innings groups regulation balls by match, innings and bowler. Runs charged are bat runs plus wides and no-balls. Legal balls exclude both. Only bowled, caught, caught and bowled, lbw, stumped and hit wicket earn credit. A stumping on a wide can earn credit. Use sum(bowler_wickets) for filtered delivery queries.
- dismissals has one row per recorded slot, including retirements. is_out excludes retired hurt and retired not out. The two exceptional off-crease IDs come from the match registries. Investigate unresolved IDs before calculating averages. Avoid joining raw dismissal rows to deliveries for run totals.
- batting_innings covers strikers and dismissed non-strikers. A player who only stood at the non-striker end without being dismissed has no row. For appearance counts use the lineup. Balls faced include no-balls and exclude wides. A dot requires a legal ball with zero team runs. Boundaries use the recorded four or six bat runs.
- For results start with matches, one row per match. Declare how ties, eliminators and no-results enter the denominator. Use pct(wins,eligible_matches) after filtering.

## Rates

Apply these functions to totals across the selected cohort. Do not average individual innings rates. Zero denominators return NULL. Report sample sizes and identify any ranking floor.

| SQL | Meaning |
|---|---|
| economy(charged_runs,legal_balls) | Runs charged per six balls |
| run_rate(team_runs,legal_balls) | Team runs per six balls |
| bowling_average(charged_runs,wickets) | Runs per credited wicket |
| bowling_strike_rate(legal_balls,wickets) | Balls per credited wicket |
| batting_average(bat_runs,outs) | Runs per dismissal |
| batting_strike_rate(bat_runs,balls_faced) | Runs per 100 faced |
| pct(dots,legal_balls) | Bowling dot percentage |
| pct(boundaries,balls_faced) | Batting boundary percentage |
| ratio(balls_faced,boundaries) | Faced balls per boundary |

Economy and run rate accept a third argument for the unit size. Use 5 for a five-ball set and state the unit. For average overs per innings include innings with zero qualifying balls in the denominator and divide legal balls by the unit size. Decimal rates differ from cricket over notation.

## Local verification and catalog

Run `python -B -m semantic_layer.verify` to reconcile delivery flags and both innings rollups against the active Cricsheet release. Run `python -B -m semantic_layer > outputs/catalog.json` after changing releases. The catalog gives active release IDs, checks, columns, types, row counts and coverage by competition, player field, tracking category or auction season. Use --provider cricsheet, players, tracking or auction to inspect one source. Missing providers are identified. A damaged snapshot fails verification. The catalog stays local.


## IPL bowling review

Use analysis_bowling_type for reviewed IPL style splits. The user-supplied classifications apply by Cricsheet ID to IPL records with missing types or a compatible family. They describe a bowler’s style, not the variation on each delivery. The raw bowler_bowling_type, original player profiles and non-IPL classifications remain available unchanged.

| Player | Cricsheet ID | Reviewed style |
| --- | --- | --- |
| Navdeep Saini (including NA Saini) | 21d4e29b | Right Arm Medium Fast |
| Shashank Singh (Punjab Kings) | 26989d80 | Right Arm Medium |
| Sachin Tendulkar | d2c2b2d5 | Right Arm Off Spin |
| Shreyas Iyer | 85ec8e33 | Right Arm Off Spin |
| Ishan Kishan | 752f7486 | Right Arm Leg Spin |

The Bengal player with the same name as Shashank Singh (df962d7e) is outside this review. BJ Rohrer remains unknown. The reviewed Wankhede IPL 2022–26 second innings includes six more legal off-spin balls for seven runs and zero wickets than the original recorded-style audit.
