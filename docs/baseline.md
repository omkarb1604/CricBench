# CricBench | Phase 0 migration audit

Local, read-only inspection of three sibling projects. This is a baseline for review. No ingestion, builds, repairs, external lookups or AI harness tests ran. The inventory is private and contains local filenames. It covers 6,330 regular files and four symlinks, excluding .git, .venv, .claude, .Rhistory, .DS_Store and __pycache__. Hashes identify the inspected bytes. They do not independently verify upstream truth or grant distribution rights.

## Source selection

| Source | Working baseline | Preserve for reproducibility | Exclude from default distribution |
|---|---|---|---|
| Cricsheet data | releases/2026-12-22T003541244471Z | manifest, release player_inputs, matched all_male_2026-12-21.zip, two event ZIPs, pipeline, semantic_layer, sample_queries, seven project skills, manual recovery provenance | Other seven releases, legacy CSV archives, personal reports, environment, local settings |
| Trajectory data | outputs for eight editions | run.py, src, manifests, matching raw inputs and enriched records, link discovery skill from Cricsheet | archive/legacy-tools, repeated records in analytical tables |
| IPL_auction_data | ipl_auction.duckdb and build_snapshot.zip | Official documents, raw extracts, alias tables, conversion rules, historical overrides, views and .cycles/verify.py for review | .staging2027-complete, intermediate DBs, personal interpreter link |

Cricsheet uses about 6 GB locally. Only .gitignore, memory/project_cricsheet_pipeline.md and pipeline/build_pipeline.py are tracked. The original trajectory and auction datasets are outside Git. A clone alone cannot recreate the system.

## Cricsheet checks

The release manifest matches the male archive, both event archives, 19 frozen player inputs and eight listed pipeline files by SHA-256. The manifest uses a personal absolute archive path. The database is 508 MiB. It has 18,845 unique matches, 10,476,440 unique match/innings/delivery_number keys, 416,052 playing XI rows and 495 event links. Preserve DuckDB 1.4.5, pandas 2.3.3 and PyYAML 6.0.3 for the baseline. Recheck clean installation before adopting new versions.

The 7,010-row legacy players table is unsuitable for an identity master. There are 10,634 alias rows for 10,589 IDs and 125 display names used by multiple IDs. Among distinct IDs, 9,279 have batting hand and 7,668 bowling type. Profiles include 8,569 dates of birth, 3,568 roles, 8,832 nonempty ESPN IDs and 8,831 distinct ESPN IDs. There is no profile country field. Derive age on a specified date. Do not infer nationality from teams.

ESPN 1093631 links Hamza Khan (44a5f2b2) and Babar Ali (c65e0275). The latter's override also cites this ID. Hold both mappings for review. The override CSV has 4,353 distinct IDs. The pending queue contains five data lines and does not measure all missing metadata. Among deliveries, bowling type is NULL on 218,060 rows and literal nan on 38,385. Striker hand has 325 literal nan values. Count valid categories explicitly.

The economy and strike rate examples in semantic_layer/metrics.yaml conflict with the analyze skill. Exclude byes, leg byes and penalties, credit only bowler dismissals and cover both dismissal slots. Wankhede IPL 2022–26 check using four known spin categories reproduced 1,950 legal balls, 2,660 runs and 83 wickets in innings one, then 1,918, 2,750 and 90. The original cohort had no second dismissal field populated.

## Trajectory data checks

Counts use match_id, innings and Id per edition. Speed means numeric speed_kmph, pitch means populated p5_pitch_length alone, and shots means non-null Shot_type. Dash indicates absent column. No repeated key differed on these three measures in the all-text comparison.

| Edition | Distinct linked matches | With rows | Export rows | Keys | Speed | Pitch | Shots |
|---|---:|---:|---:|---:|---:|---:|---:|
| IPL 2022 |74|74|17912|17912|12604|13687|—|
| IPL 2023 |74|74|35726|17863|14624|16921|—|
| IPL 2024 |74|71|34206|17103|14694|16141|—|
| IPL 2025 |74|73|17212|17212|12451|16130|—|
| IPL 2026 |74|74|17523|17523|13901|16345|17502|
| Men's T20 WC 2022 |45|42|19698|9849|6631|9375|—|
| Men's T20 WC 2024 |55|52|22886|11443|7966|11006|—|
| Men's T20 WC 2026 |55|53|25068|12534|9559|11890|12514|

190,231 raw rows reduce to 121,439 keys, 92,430 with speed. Maximum multiplicity is two. Whole-row hashes differ on 4,592, 4,470, 2,559, 3,043 and 5,805 keys respectively in IPL 2023, IPL 2024 and the three World Cups. Compare typed fields and raw inputs before choosing records. Differences in Extras_Runs, Dismissed, summary fields and Shot_type_id may include formatting. No evidence here establishes which version is authoritative.

Manifests also repeat links in some years. src/pipeline.py concatenates match outputs. Validate uniqueness before fetching and after combining. Linked IDs without rows need explicit no-play or missing-data reasons.
- IPL 2024 rrkr05192024243075, shahm05162024243071, ahmkr05132024243068
- IPL 2025 bckr05172025260860
- T20 WC 2022 auen10282022209261, nzaf10262022209255, afir10282022209260
- T20 WC 2024 inca06152024239635, usir06142024239632, slnp06112024239625
- T20 WC 2026 irzm02172026268096, nzpk02212026268112

IPL 2022–24 edition key totals equal Cricsheet's delivery totals. For 2025 and 2026, daily comparison using the date embedded in the trajectory data match IDs found differences matching Cricsheet match 1473495 on May 8 (63 rows), match 1473469 innings 3–4 (10) and match 1529281 innings 3–4 (4). This explains the counts provisionally. It is not a verified delivery crosswalk.

## Auction checks

The root database contains 7,541 unique season and Cricbuzz ID pairs for 1,904 distinct IDs over 2008–27. Root auction_players.csv has the same count and zero rows missing in an EXCEPT ALL comparison from the database. One country is missing. Cap status has 772 blanks and 26 associate classifications. There are 13,754 bid rows across ten seasons. Of 1,719 sold or RTM rows, 1,025 have positive published bid counts. No published bid rows for purchases in 2008–17 does not mean no bidding. Keep reported historical evidence separate. Preserve historical USD conversion, disputed prices, cap overrides, RTM and roster semantics from README.md.

The root ZIP passed CRC checks. Nine top-level .cycles Python scripts matched archive members byte for byte. verify.py is outside the archive and expects test.db, rebuilt.db and a parent database. Staging versions of finish.py and export27.py differ. The staging interpreter points to Cricsheet's virtual environment. The documented offline build sequence is build.py, finish.py, export27.py in an isolated extraction. A clean rebuild remains untested. The live fetcher fixes 2027, page range and team IDs. Historical acquisition is not established as repeatable from live sources.

## Dependencies and release gates

- Cricsheet refresh.sh orchestrates cricsheet_download.sh, refresh_player_styles.py and refresh_duckdb.py. Sources include cricsheet.org/downloads/all_male.zip, event downloads, cricsheet.org/register/people.csv and site.web.api.espn.com/apis/common/v3/sports/cricket/8048/athletes. Keep manual Cricmetric recovery separate. Bash, curl, unzip, fcntl and symlinks need portability review.
- The original trajectory data pipeline uses source results pages and an innings commentary feed, with pandas, requests and beautifulsoup4. The hawkeye-data-seek skill and write-manifest.py hardcode the original path. The skill's edition list misses IPL 2022. Resolve external-access rules explicitly for recipients.
- Auction fetch.py uses curl and www.cricbuzz.com/api/cricket-auction/. Preserve original source URLs on records and the archived official documents privately until permissions are known.
- Preserve analyze, visualize, refresh, deep-dive, hawkeye-data-seek, cricmetric-refresh and create-site knowledge. ChatGPT Sites and local reference decks require separate capability and rights checks. No general auction skill or verified three-provider ID mapping was identified.
- Before distribution, verify data and reference rights, rebuild offline, compare source and rebuilt tables in both directions, reconcile player and tracking exceptions, test a clean install with original folders unavailable, then run identical benchmark questions across harnesses. No distribution clearance is implied.
