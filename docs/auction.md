# IPL auctions, 2008–2027

See [manual updates and change reports](manual-updates.md) for new matches, profiles, tracking tracking and IPL seasons.

Open a read-only connection with `from pipelines.auction import connect` and `db = connect()`. Start with `FROM season_coverage ORDER BY season`. The three convenience views exist in this connection only.

| Question | Start here | Counting unit |
| --- | --- | --- |
| Who appeared, in what role and with what outcome? | player_seasons | season and cricbuzz_player_id |
| Who was bought and for how much? | purchases | sold or RTM player-season |
| Who bid at each step? | bid_history | published bid, team is the bidder and buying_team is the buyer |
| Which teams contested a player? | team_contest_results | season, player and team, with runner_up_evidence |
| How much purse was available? | auction_room, player_purse_shares | pre-call team position or share of full purse |
| What order did calls occur in? | auction_calls, historical_auction_calls | reported groups, check order_evidence where available |
| How did squads change? | auction_day_roster_ledger | roster entry |

Keep auction_role specific to that season and source. Use auction_players for the original role column, tracker fields, price notes and source links. Use confirmed cap_status with cap_source. Missing caps remain unknown. Keep unsold, no_recorded_result, unauctioned, retention and other methods separate. No ESPN or Cricsheet join is required.

Use final_crore once per purchase for spending. Never sum it across bids. Keep base price, published salary, purse cost and individual bids distinct. The baseline retains original price strings, historical USD conversions in exchange_rates and 2011 corrections. For bidding questions report coverage. Only 1,025 of 1,719 purchases have published bid rows. A missing trail says nothing about competition.

## Offline installation and recovery

Install requirements.txt. Supply the private, audited build_snapshot.zip separately. From the project root run

```sh
python -B -m pipelines.auction build data/inbox/build_snapshot.zip
python -B -m pipelines.auction verify
```

Later builds can omit the path to reuse the stored archive. Only the pinned archive may run. Its build.py, finish.py and export27.py run in temporary storage because the export step also finalizes auction_bid_replay. Only the database is published. No fetch script runs. The 31 original relations have count and row hash checks in baseline.json for the pinned DuckDB version. For exact schema and duplicate-sensitive comparison in both directions use `python -B -m pipelines.auction verify --against PATH_TO_REFERENCE_DB` with a trusted original.

Annual additions are manual and separately requested. Review new source material and corrections before updating the baseline. The separate annual importer extends the frozen baseline with reviewed season packs.
