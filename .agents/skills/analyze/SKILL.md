---
name: analyze
description: Compare cricket performances, rankings, splits and match outcomes with local Cricsheet SQL.
---

# Cricket analysis

Read instructions/core.md from the CricBench root before acting.

Read docs/metrics.md. Use semantic_layer.connect() and inspect the installed schema. Resolve exact aliases and teams before filtering by ID. For events check match_events edition_year and stage. For IPL seasons use season_year from deliveries, including for match-level cohorts after deduplicating match IDs. Verify venue spellings and disclose any franchise renames included.

Use regulation_balls by default. For average overs per innings, first enumerate eligible innings, then left join the filtered legal-ball totals, filling absent qualifying balls with zero only where classifications support that claim. Use analysis_bowling_type for master-first subtype splits across competitions, bowling_group for reviewed family totals and recorded_bowling_group for the historical audit. Inspect bowling_group_source and report mixed and unknown families separately and retain NULL subtypes within each known family. Divide by the correct unit. For rates sum counts before division. For batting averages include non-striker dismissals from dismissals and avoid multiplying scoring rows. Use matches for results.

Check distinct keys and counts before and after joins. Reconcile totals against a simpler rollup. Report exposure for rankings, justify any minimum and show ties. Preserve the release, cohort and exclusions for follow-ups. Show exact executed SQL, bound parameters and subsequent calculations inline.
