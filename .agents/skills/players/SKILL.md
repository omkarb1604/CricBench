---
name: players
description: Resolve player identities, styles, ages, countries, roles and missing metadata in CricBench.
---

# Player profiles

Read instructions/core.md from the CricBench root before acting.

Read docs/players.md. Start with pipelines.players.connect() or semantic_layer.connect(with_players=True) for delivery questions. Inspect player_aliases and ambiguous_aliases, narrow by appearances and team, and ask if multiple plausible IDs remain. Deduplicate aliases before joining. Verify provider_ids before crossing providers.

Use age_on(birth_date, reference_date) and state the date. Separate ESPN cricket affiliation, representation, eligibility and birthplace. Keep playing_role separate from auction_role. Check field_provenance before applying present-day values historically.

Use coverage for unique players, exposure for delivery coverage and missing_fields for actionable gaps. Report unknowns and distinguish unavailable fields from collection errors. Prioritise the configured leagues and top-country fixtures for follow-up without removing other players.
