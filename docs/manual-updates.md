# Manual updates

Ordinary questions query the active DuckDB files. No scheduled requests or downloads occur. Use the launcher from the checkout root with optional enrichment installed. Get explicit approval before external access, including new sites during source review. Record the starting combined release with `python3 cricbench.py releases capture`. Use status and capture again after a successful change. The assistant runs the workflow and handles source preparation for the user.

## “Refresh the cricket database”

With approval for Cricsheet downloads, the Register and ESPN, run

```sh
python3 cricbench.py refresh cricsheet --fetch
```

This requires an installed Cricsheet and matching Player Master. Each run checks the full men's YAML archive, both men's World Cup JSON archives and the Register. It compares match IDs and ZIP member CRC and size, records full archive SHA-256 hashes and requests pending eligible ESPN profiles using the previous response cache. Completed profiles and previously confirmed 404s are skipped. No ESPN request is needed when the queue is empty. Reviewed styles stay in place. Unambiguous styles for new players can become delivery overrides.

Changed archives trigger a full local build. An isolated registry stages both snapshots. Match, scoring, player and lineup checks run before a single transaction switches the pair. A concurrent change, missing prior match, damaged archive, Register ID loss, failed ESPN transport or validation failure stops publication. Review legitimate upstream removals separately. A changed Register alone can update the Player Master. Identical data keeps the prior IDs.

Return the dated outputs/refresh-*/refresh-changes.md file. Inspect added and revised IDs, cutoff, row changes, missing fields and identity review. Removed positions compare match ID, innings and delivery number. An edited delivery at the same position is a revision, not a removed position. A failed run records the error. Do not describe an unsuccessful run as current. Without --fetch, refresh cricsheet checks and reuses the installed local snapshot. Historical analysis uses [release replay](releases.md).

## “Get India's T20 tracking from the last six months”

Run `python3 cricbench.py tracking plan --team India --months 6`. Follow [tracking](tracking.md) to identify missing scorecard URLs, preview with tracking add and fetch only the approved URLs. This is a separate, targeted operation. Investigate any apparent duplicate fixture before downloading. No tracking requests belong to the regular refresh.

## “The 2028 auction happened. Update everything we did for 2027.”

Treat this as an annual database update. The year is the IPL edition. Use the current auction snapshot as the starting point. Verify the edition, teams, auction date, cycle and page range for the requested year. The example below uses the 2027 team IDs and pagination only as an illustration. Adjust them to the new event.

```sh
python3 cricbench.py auction collect --season 2028 --pages 16 --teams 58 59 61 62 63 64 65 255 966 971 --details --evidence
```

Preview first. Get approval for the listed Cricbuzz results, team and player bids, team page, IPL sold page and any other needed sources. Append --fetch to run. The page count is an explicit bound. Verify the final page and check for additional results before claiming completeness. Requests are serial with a pause. Keep the dated or unique data/auction-* folder. A partial batch cannot be applied.

The assistant completes the following review in the generated folder. Avoid asking the user to reconstruct raw files. Use the 2027 tables in [auction](auction.md) as schema examples. Retain evidence URLs and report unavailable evidence. Do not treat missing records as unsold.

1. Check the draft auction_players.csv against the tracker. Add pre-auction entrants without documented results as no_recorded_result and documented retirements as retired_before_auction. Preserve their source status. Review cap source, price notes, shortlist links and missing country. Published bid counts and cycle fields are derived on import.
2. With --evidence, reconcile the four draft CSVs for official_sales, official_team_purses, team_purses and squad_limits. Resolve blank IDs with corroborated aliases, team and price. Check RTM separately. Stop if source layout changes or a sale conflicts.
3. Obtain the official IPL shortlist and supporting evidence for auction-day changes. Fill official_shortlists and style_inputs using printed names, roles, caps, reserve prices, DOB and bowling styles where available. Link by reviewed list number, never an unqualified name match.
4. Fill auction_seasons from the verified Mega or Mini classification and cycle. Put the documented auction date in auction-date.txt as YYYY-MM-DD. For multi-day events review how to represent the dates before reducing them to one roster snapshot.
5. Fill auction_calls with ordered groups, phases, passed calls, recalls, buyer IDs, overseas flags, prices and order evidence. Identify proxy ordering explicitly. A final result list alone cannot reconstruct prior passed calls. Use sold as the successful call outcome including RTM while preserving rtm in player status.
6. Run `python3 cricbench.py auction apply data/auction-REPLACE-WITH-BATCH-NAME`. The importer rebuilds from the pinned baseline and retained annual packs, checks the next season, parses published bids and derives unsold results, room views, roster and style links. Sales, winning bids, team summaries, opening and closing funds and squad counts must reconcile. A failure leaves the old release active.
7. Run `python3 cricbench.py auction verify`. Compare season_coverage, team balances, auction_room, auction_bid_replay and auction_day_roster_ledger with the reported event totals. Report missing evidence and unresolved mappings. If a future provider omits a required trail, retain the batch and explain the gap instead of fabricating bids or silently relaxing validation.

The annual importer supports the reviewed 2027-style INR format. It cannot infer future rule changes or independently certify that all source pages were published. Annual inputs persist with their release. Offline builds reuse those inputs.
