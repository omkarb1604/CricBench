# Cricsheet offline baseline

See [manual updates and change reports](manual-updates.md) for new matches, profiles, trajectory data and IPL seasons.

This provider targets the audited men's release `2026-12-22T003541244471Z` through 21 December 2026. It builds a DuckDB database from YAML, two event archives and 19 frozen player inputs. The input specification and reference fingerprints are in config/cricsheet.json and config/cricsheet_checks.json. They contain no personal source paths.

## Use the installed release

Run from the checkout root in a Python environment with requirements.txt installed. See [setup](setup.md) for the managed interpreter. Use one connection for all queries in an analysis.

```python
from pipelines.cricsheet import connect

with connect() as db:
    print(db.execute("SELECT count(*), max(date) FROM matches").fetchone())
```

The connection checks the active snapshot and opens it read-only. No network access is needed. Audit the active release independently with:

```sh
python -B -m pipelines.cricsheet --verify
```

## Reproduce from source files

A code-only clone contains no private inputs. To install the baseline, supply the 22 authorised files under data/inbox using the relative names in config/cricsheet.json. Preserve batters/ and bowlers/ subfolders. The pinned SHA-256 digests are checked before parsing. With an installed release and no inbox the adapter reads the retained raw snapshot. Reserve several GB for temporary CSV batches and database creation.

```sh
python -B -m pipelines.cricsheet --workers 4
```

Repeated installation of the same revision reuses the active snapshot. To exercise a full independent rebuild use a fresh checkout with the same input set. Keep the dependency versions pinned, especially DuckDB 1.4.5 for row hashes. Runtime inputs, registry, intermediate CSVs and DuckDB outputs are excluded from Git.

## Data and validation

The parser and identity rules were adapted from the verified local Cricsheet pipeline. Source files are retained byte for byte. Temporary parser output is removed after each run. The store preserves the validated database and summary.json. The parser checks the source delivery count, match IDs, orphan records and delivery order. Validation compares seven table counts, Wankhede spin metrics, innings totals and order-independent row fingerprints. Fingerprints are regression checks, not proof of byte identity. For comparison the three delivery style fields convert literal nan to SQL NULL. The delivery fingerprint excludes the four bowling fields below. Independent SQL checks reconcile all four against the raw scoring fields on every delivery. All other fields are compared as recorded.

bowler_wickets_so_far counts only earlier dismissals credited to this bowler within the innings. Both dismissal slots count bowled, caught, caught and bowled, lbw, stumped and hit wicket. A stumping on a wide counts. Run-outs and retirements do not. The count continues across spells and resets at each innings. The general is_wicket and over_has_wicket fields retain their original meanings.

Use player_profiles and player_identities for ID-based work. A player can have more than one alias. The legacy players table is retained for historical compatibility. The two disputed ESPN mappings for 1093631 must not be used for enrichment until resolved. Missing styles are unknown. The Player Master, including its country and coverage reporting, is a later phase.

## Update policy

This is a fixed-snapshot builder. It performs no live collection or scheduled refresh. The intended regular sources are Cricsheet and ESPN. Preserve verified styles if ESPN fails and report outstanding records. Cricmetric recovery is manual and limited to available style evidence. It cannot be assumed to replace profile metadata. Auction work is annual on request. Trajectory data imports cover only the requested scope.

## Bowling figures

- `bowler_runs_conceded` adds bat runs, wides and no-ball extras. Byes, leg-byes and penalty runs are excluded.
- `bowler_wickets` counts the credited dismissals on the current delivery using both slots.
- `bowler_runs_conceded_so_far` and `bowler_wickets_so_far` are the bowler's innings totals immediately before this delivery. They continue across spells and reset each innings.

Aggregate the two current-delivery fields for a cohort. Summing the running totals would count earlier deliveries repeatedly.

```sql
SELECT 6.0 * sum(bowler_runs_conceded) / nullif(sum(legal_delivery), 0) AS economy,
       sum(bowler_runs_conceded) / nullif(sum(bowler_wickets), 0) AS bowling_average,
       sum(legal_delivery) / nullif(sum(bowler_wickets), 0) AS bowling_strike_rate
FROM deliveries
```
