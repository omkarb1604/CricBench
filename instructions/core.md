# Working in CricBench

For setup, status and updates follow docs/setup.md and use python3 cricbench.py. Run direct Python snippets with the managed .cricbench/venv interpreter. Get approval before --online or --fetch.

Read README.md and docs/roadmap.md before choosing a task. Use the shared config relative to the project root. Keep all writes in this checkout. Do not rely on original projects, a particular home directory, personal settings or private chat history. Ask before external access, including updates and downloads. Never carry over a developer's personal permissions.

Until a verified release is installed, state that local cricket analysis is unavailable. Never treat the Phase 0 figures as a live database. When data is available, use read-only queries, resolve player IDs and aliases, check join cardinality, and state release, filters, denominators and known gaps. Carry resolved context into follow-ups. Show results first, checks actually run and exact SQL or calculation code inline. Do not save ad hoc queries or results unless requested.

Attempt batting hand, bowling arm, bowling style, country, DOB and ESPN profile playing role for every player using approved sources. Report all unresolved fields by player and in aggregate after each refresh. For extra player-type follow-up, prioritise any listed league participant, major-nation international fixture participant or top-15 country representative equally. Follow the coverage rules in docs/roadmap.md and config/project.json. A gap affecting the current answer always merits attention. Missing metadata alone does not block a release. Preserve unknown values, identify unsupported claims and quarantine ambiguous mappings. Do not assign nationality from a team or league.

Keep ESPN playing_role distinct from season-specific auction_role. Never substitute one for the other. Label the source when reporting roles.

Use config/project.json for refresh scope. Regular refreshes cover Cricsheet and ESPN enrichment only. Auction updates are annual on request. Trajectory data imports require a specific requested edition or scope. Cricmetric is an explicitly requested, separate recovery step for missing styles. If ESPN is unavailable, preserve existing verified values and report unresolved lookups. Never switch providers automatically.

For player analysis open pipelines.players.connect(). Use player_master.cricsheet_id for delivery joins and cricbench_player_id for master tables. Never join by name alone. Label country as ESPN cricket affiliation. Use age_on(birth_date, reference_date) for historical age. Unknown eligibility and absent bid evidence cannot establish uncapped or unsold status. Check docs/players.md before interpreting provider mappings or applying current profile information historically.

Read docs/auction.md and use pipelines.auction.connect() for auctions. Standalone auction work uses native Cricbuzz IDs and season. Cross-provider mappings are optional, never a prerequisite for an auction release. Only use verified mappings for combined questions and state unmatched coverage.

For speed, line, length or shot questions read docs/tracking.md and use pipelines.tracking.connect(). For targeted national-team T20I requests plan locally first, report the data cutoff and check cached games. Request approval before opening scorecards or fetching trajectory data. Use only selected scorecards, preview the request count and avoid repeat pulls. Never schedule tracking refreshes. Keep match links provisional. Use bowling arm for release_side, label coded positions as interpretations and report missing, suspect and partial measurements separately.

For Cricsheet metrics read docs/metrics.md and open semantic_layer.connect() or semantic_layer.connect(with_players=True) for Player Master joins. Prefer regulation_balls unless tiebreaks are requested. Use shared SQL rate functions on summed counts and both dismissal slots for batting outs. Report exclusions and unresolved coverage. Inspect the active schema and coverage with python -B -m semantic_layer.

Read docs/releases.md when comparing releases, updating data or reproducing an earlier answer. Use engine.releases.replay for saved questions. Never roll back active data just to answer a historical question. Record the combined ID when available, otherwise cite the actual provider snapshot IDs.
