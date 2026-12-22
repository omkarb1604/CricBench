---
name: auction
description: Analyze IPL auctions or update a season including bids, RTM, purses and rosters.
---

# IPL auctions

Read instructions/core.md from the CricBench root before acting.

Read docs/auction.md. Open pipelines.auction.connect(). Start with season_coverage. Use season plus cricbuzz_player_id for player_seasons, purchases and bid_history. Check bidder versus buyer. Use team_contest_results for losing bids and preserve runner_up_evidence. Do not assume a missing bid trail means no competition.

Sum final_crore once per purchase including RTM. Keep published salary, purse impact and auction price distinct. Check price_note, historical conversions, cap_source and missing statuses. For auction order respect reported groups and chronology evidence. Use auction_role for register classifications.

No ESPN or Cricsheet mapping is required. For a new auction follow docs/manual-updates.md through collection, reviewed evidence preparation, season import, verification and capture. Handle source reconciliation for the user. Raw downloads alone do not complete the update. Explain specific gaps if publication is blocked.
