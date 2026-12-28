# Trajectory data

Trajectory data imports are independent and targeted. No scheduled refresh, result-page crawling, or automatic network fallback. Ordinary CricBench queries read local data only.

## Tracking fixture inventory

Use the [tracking-fixtures skill](../.agents/skills/tracking-fixtures/SKILL.md) to record scorecard links in `data/tracking_fixtures.csv`. The inventory includes upcoming fixtures and can be updated from approved public listings without requesting any commentary feeds. The active tracking release and raw cache determine which deliveries are available locally. Keep the CSV with private project data.

When a question requires a missing feed, preview the selected match and innings requests below and obtain explicit approval for that batch. Fixture discovery and feed acquisition have separate approvals.

## Asking for recent India T20Is

From the CricBench root, first run the local planning command in the project environment.

```sh
python -B -m pipelines.tracking plan --team India --months 6 --until 2026-12-22
```

The example covers 22 June through 22 December inclusive. The local Cricsheet release stops on 21 December. Report that cutoff. The plan lists 23 fixtures and makes zero web requests. Local dates use whole calendar months. The plan uses men's international T20 and IT20 records, excluding IPL and domestic matches.

Only the optional plan and connect(with_fixtures=True) use Cricsheet. fixture_candidates requires a unique match in both directions on competition family, match date encoded in the source match ID and delivery counts in each of innings 1 and 2. Candidates are provisional. Recheck team names, the date and scorecard before interpreting collisions or assuming a game is missing. Extra innings never join by ball number. There is no player or delivery crosswalk.

## Targeted updates

1. Review local fixtures, match_coverage and raw inputs first. After explicit approval, obtain the exact scorecard URLs for the specific gaps. The importer uses the private `data/tracking_source.json` file with a `scorecard_hosts` array of approved hostnames and a `commentary_base_url` HTTPS directory. Local queries and retained-data rebuilds work without this file. Use an existing season slug or t20i-YYYY for international fixtures outside the World Cup.
2. Preview with `python -B -m pipelines.tracking add --edition t20i-2026 URL1 URL2`. Substitute the actual links. No requests are made. Duplicates and every match with a local raw file are skipped. A link without tracking could mean no play. Do not blindly retry it.
3. Only after approval, install the optional requests dependency from requirements-enrichment.txt if needed and append `--fetch`. Requests go to the source commentary feed for the selected innings, serially, with a two-second pause per request. There are no automatic retries or extra innings probes. Default is two innings. Use `--innings 1`, 3 or 4 only when the scorecard supports that expectation. Group matches by expected innings. A transport or parse failure stops the batch. Completed innings remain in data/tracking_cache for the next explicitly approved attempt. Existing raw matches are never automatically repaired or replaced.
4. The active snapshot changes only after validation. Review coverage after each import. A nonempty response can still be incomplete. Compare with the scorecard when necessary. Do not label a single innings as a failure without evidence.

## Read and rebuild

```python
from pipelines.tracking import connect
with connect() as db:
    print(db.execute("SELECT * FROM coverage ORDER BY season_slug").fetchall())
```

Use `python -B -m pipelines.tracking verify` for hashes and delivery totals. The build command reuses the active source snapshot when installed. A fresh installation needs private data/tracking_seed/<edition>/links.csv and raw/<match_id>.csv for all eight baseline editions. A Git clone carries no private CSVs. A rebuild without the baseline is rejected. The optional reconciliation module accepts a directory containing the original edition exports and compares them with the private seed.

## Interpretation

Use (match_id, innings, Id) as the key. Numeric Id is provider-specific. The complete raw files remain in the source snapshot. balls contains the selected analytical columns and unmodified Ball_Line_Length, Ball_Speed and ZAD. The codebook in pipelines/tracking/codes.py is an interpretation, not provider documentation. Wides and no-balls include compound Detail codes. delivery_faced excludes wides. legal_delivery excludes both. Check coverage for each sample and preserve unknowns.

The following results describe the initial eight editions. The original installation's private reconciliation report records the per-field comparison. All 190,231 exported rows had matching raw keys. The 68,792 additional copies agree on the compared tracking and scoring fields after numeric comparison. 513 of 525 listed matches have rows. Four have only one innings. The 12 missing matches have no assigned explanation. There are 495 loose match candidates. The seven table Cricsheet database remains unchanged.

- balls.speed_kmph accepts finite positive numeric values with kph or no unit. Seven mph-labelled strings remain unresolved. The speed_review view includes those, invalid strings and eight positive readings outside a provisional 45–165 kph screen. Use screened_balls for exploratory rankings and report this screen. Never silently rescale.
- Pitch codes use one-based positions P1 through P6. There is no extra P0 in the observed strings. Four-value rows keep only P1–P4. Of 6,122 such rows, 3,752 mention full toss in commentary, compared with 137 of 111,495 six-value rows. Missing pitch data alone cannot prove a full toss.
- The partial_coordinates view exposes a separate hypothesis for 484 leading-blank strings. In 443 five-token strings all final pairs fit the observed P5/P6 ranges. Of these, all 102 mentioning yorker have a candidate P5 at most 28. Do not pool candidates with complete rows. Another 41 have two trailing values. Three bare pairs are unsupported.
- P1 and P6 covary (r about 0.81), as do P2 and P5 (r about 0.77). P5 medians where commentary mentions yorker, good length, short of and bouncer are 25, 43, 46 and 56. Word matches can describe intent or another ball. Thresholds are approximate. P4 is unresolved.
- Use release_side(p3, bowling_arm) only with a known bowling arm. Low codes 1–19 for right-arm and high codes 20–39 for left-arm predict over the wicket. Unknown arms and out-of-range codes return NULL. In an exploratory sample of 640 unambiguous over/round commentary mentions with a unique ESPN display-name candidate, the arm rule agreed on 620 versus 217 for the old batter-hand rule. The names were a diagnostic sample only. No association was stored as a provider identity.
- deviation reproduces P1 minus P6. Its median is 4 for low P3 and 0 for high P3 in complete six-value records. It mixes coordinate geometry and approach angle. Do not interpret it as physical swing, seam or turn.

## Storage check

At baseline, the full DuckDB file occupied 16,527,360 bytes in the preview. A Zstandard Parquet export of balls alone took 7,945,228 bytes. Ten repeated local grouped coverage queries averaged about 2.84 ms in DuckDB and 3.25 ms in Parquet. This small warm-cache test compares different packaging scopes. Use DuckDB for local views and checks. Parquet remains an optional future distribution format.

Use partial_pitch_review to inspect the 443 five-token candidates. Of 428 with a comparable earlier P3 for the same bowler and innings, 388 fall on the same half of the release grid as the last available P3. This checks consistency only. A bowler can change sides. Keep P4 unresolved and exclude candidates from standard pitch counts.
