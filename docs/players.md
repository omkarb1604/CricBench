# Player Master

The player snapshot is a separate DuckDB database pinned to one Cricsheet release. Use the project environment with requirements.txt installed. No external requests are made by analysis, verification or the offline build.

## Query

```python
from pipelines.players import connect

with connect() as db:
    print(db.execute("""
        SELECT p.display_name, p.cricsheet_id, p.country, p.playing_role,
               age_on(p.birth_date, DATE '2025-04-01') AS age_at_reference
        FROM player_master p
        JOIN player_aliases a USING (cricbench_player_id)
        WHERE a.alias = 'V Kohli'
    """).fetchall())
```

Use players_today for age in completed years today. age_on returns NULL for unknown DOB or dates before birth. A Feb 29 birthday advances on March 1 in a non-leap year under the DuckDB age convention. A competition's own eligibility rule takes precedence.

- player_master has one row per Cricsheet ID. Internal UUIDs derive from the literal Cricsheet ID, including leading zeros. display_name falls back to the Register or match alias if full_name is unavailable.
- cricket.deliveries joins by striker_id, non_striker_id or bowler_id to player_master.cricsheet_id. The original delivery classifications remain frozen for reproducibility. Use semantic_layer.connect() for master-first classifications across the full release. Both player connections expose bowling_arm (NULL if unknown), bowling_family, bowling_subtype and bowling_source on player_master and players_today. The original arm is recorded_bowling_arm. Profile coverage reports still measure original metadata. See [classification rules](metrics.md).
- player_aliases and ambiguous_aliases support discovery. Disambiguate with appearances before attributing results. Joining by name alone can duplicate rows.
- provider_ids contains dated Register mappings. Use provider, external_id and is_primary when appropriate. Register observation date is not a historical validity interval. Only verified links can support combined questions. Auction imports are independent and use season plus native Cricbuzz ID.
- appearances preserves the exact team and alias in each recorded lineup. international_history summarises observed matches by player, team and format. First and last observed dates do not establish career debut or retirement.
- country means ESPN cricket affiliation where the athlete's team matches a national or representative team observed in Cricsheet and its flag matches the abbreviation. This can include West Indies and England. It does not establish citizenship, birthplace or overseas status. espn_team and espn_flag retain the observed labels. eligibility deliberately has no rows until dated rules and evidence are available.
- For a verified identity, the latest valid ESPN DOB supersedes the frozen date. Superseded dates remain in identity_review for audit. Missing or invalid responses preserve a trusted prior DOB. Use the master for age calculations.
- playing_role comes from ESPN position.name or an existing profile. Unknown values remain missing. Auction classifications stay separate. Treat profile fields as snapshot observations, not evidence of roles in past seasons.
- bowling_style preserves ESPN descriptions where available, with broader frozen classifications as fallback. bowling_arm interprets legbreak as right-arm wrist spin. The original style overrides are retained. Contradictions and superseded identity links are in identity_review. An ESPN ID previously shared by Hamza Khan and Babar Ali requires both Register ownership and a match of name and DOB for Hamza Khan. The old Babar Ali enrichment is excluded.

## Evidence and gaps

field_provenance has one row per known field. Older observations with no original timestamp have NULL observed_at. Frozen overrides cite their saved source. missing_fields has a row per unresolved field, ID, source, attempt timestamp when available, reason and follow-up priority. Provider responses are preserved in the private inputs as selected fields. No missing profile is silently treated as an uncapped player.

coverage and priority_coverage count distinct players. competition_coverage counts unique participants per competition and season. Source season is preferred, with calendar year fallback. exposure measures populated classifications across all delivery records, including illegal balls. Missing_by_competition gives detail. High priority is assigned if any configured league, major fixture or top-group representation qualifies. All players remain eligible for standard enrichment. The report CSVs live beside players.duckdb and stay out of Git.

## Build and verify

1. Install and verify the pinned Cricsheet release. For live collection only, install requirements-enrichment.txt. Get explicit approval for the Register and ESPN endpoints before making any request.
2. After approval, use `python -B -m pipelines.players.register` to download the Register to data/player_inputs. Run `python -B -m pipelines.players.lineups` to extract exact lineup IDs from retained match headers and record the parent ID.
3. After ESPN approval, use `python -B -m pipelines.players.fetch` for the athlete endpoint. It resumes missing and failed IDs, skips completed profiles and HTTP 404 responses, and stops dispatching on HTTP 403 or 429. Preserve the cache. For a separately approved full recheck start with a fresh working cache after retaining the prior snapshot.
4. Run `python -B -m pipelines.players` offline. Run `python -B -m pipelines.players --verify` to verify hashes, parent, counts and coverage. Use `--replay` to reuse retained source observations. Unchanged versions are idempotent. Rebuilding in a separate installation requires the matching parent release and private inputs. They are not in Git.

Collection is explicit and unscheduled. Access failures and missing upstream fields are different reasons in the coverage report. The process never launches Cricmetric.
