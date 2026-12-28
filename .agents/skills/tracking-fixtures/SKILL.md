---
name: tracking-fixtures
description: Maintain CricBench’s tracking fixture inventory for men’s T20Is, ODIs and Tests, including upcoming matches. Use for fixture discovery, scorecard gaps and selecting matches for an approved on-demand ball-by-ball import.
---

# Tracking fixtures

Read instructions/core.md and docs/tracking.md. Use `data/tracking_fixtures.csv` as the local discovery inventory.

## Discover fixtures

1. Filter the inventory by format, teams, date range and series. Check the installed Cricsheet cutoff and `match_coverage` when relevant. Ask for a scope only when it cannot be inferred.
2. Use the user-approved scope to inspect the source’s public fixture or series listings for gaps and newly announced matches. Reuse one listing for all requested formats. Prefer the selected series or a recent date window. If the source limits or denies access, stop and report the gap.
3. Record the exact published scorecard URL, including meaningful query parameters, and the listing it came from. Use `pipelines.tracking.target.scorecard_id` to validate the URL and key. Upsert by tracking match ID and preserve other rows. Reconcile apparent reschedules and conflicting IDs against the fixture evidence before updating. Keep blank fields where the source is silent.
4. Store `tracking_match_id,date,format,team1,team2,fixture,status,scorecard_url,source_url,observed_on`. Dates use ISO format. Formats are `T20I`, `ODI` and `Test`. Use `scheduled` for announced future fixtures, `played` for listings with a score, `no_score` for finished or abandoned fixtures with no score shown, and `unknown` when status is unclear. Retain the last observation date. Validate unique IDs and write the updated CSV atomically. Report additions and gaps. A fixture or scorecard is evidence of a listing.

## Fetch for a question

1. Use local ball-by-ball data first. For a question with a remaining gap, select only the relevant matches with play recorded. Verify the teams, date and innings count against available evidence. Follow the `hawkeye-data-seek` workflow for tracking interpretation and validation.
2. Preview `python3 cricbench.py tracking add --edition t20i-YYYY URL` from the project root. For ODIs and Tests use `odi-YYYY` and `test-YYYY`. Group matches by the actual number of innings and provide `--innings` where needed. Report the selected matches and the maximum requests from the preview.
3. Wait for explicit approval for that feed batch before appending `--fetch`. Approval to inspect fixtures or a past fetch approval does not authorize a new feed batch. Keep fixture discovery and feed acquisition on demand. Use the importer’s existing cache and stop on errors or access limits.
4. Run `python3 cricbench.py tracking verify` and check the new matches in `match_coverage`. Check field coverage only for the question at hand. Track cache state from the active release and raw cache.
