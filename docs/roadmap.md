# CricBench implementation plan

The [local audit](baseline.md) records the baseline. The private inventory remains outside this repository. Original source projects are read-only references during migration. A working distribution must run without them.

## Coverage decisions

Attempt to fill batting hand, bowling arm, bowling style, country, DOB and ESPN profile playing role for every Player Master ID from approved sources, including players with no recorded bowling. Preserve partial information and record the source and meaning of country separately from nationality, birthplace, representation and auction eligibility. Never invent a missing value.

Store ESPN athlete position.name as Player Master playing_role with its source and observation date. Preserve auction_players.role separately by player, season and source as auction_role. Use the former for player profiles and the latter for auction classifications. Never backfill one from the other or apply a current profile retrospectively. Report profile coverage over all players and auction role coverage over player-season records separately.

Each refresh should report known and missing counts per field over the full master, plus a player-level list of unresolved fields with stable ID, name, source checked, last attempt and reason. Distinguish unpublished information, pending lookup, failed requests and conflicting sources. Include gaps even when unchanged or outside priority competitions. Summarise in the refresh report and flag relevant gaps in individual answers.

Priority controls extra follow-up only. Report missing metadata for every competition and season. For batting hand, bowling arm and bowling style, give equal top priority to anyone in a listed competition, anyone playing Tests, ODIs or T20Is between major nations, and anyone representing a top-15 cricket country even outside those fixtures. Any one condition qualifies. A Kuwait player in ILT20 qualifies through ILT20. Add other leading domestic competitions as identified. Keep other gaps visible with routine follow-up unless the question makes them relevant.

The configuration uses display names. Map provider aliases before applying filters. The user-approved group in config/project.json is effective 22 December 2026 across all three international formats. Evaluate priority from observed participation, separately from ESPN profile affiliation. Do not infer representation from nationality or franchise. Record the agreed list and effective date with each release.

Measure coverage by distinct eligible players and by opportunities in the question. For bowling style, use players who bowled and the share of deliveries with known style. For age, use distinct players in the cohort with a valid DOB on the reference date. For tracking, show measured deliveries over all eligible delivery keys, including rows without speed. Preserve unknowns and distinguish absent fields, unavailable matches and true zeros.

An unrelated missing profile goes in the backlog. Prioritise missing regular participants in major leagues and gaps that could change a ranking, threshold or answer. State the affected denominator and qualify any partial answer. A missing field alone never blocks the release. An ambiguous ID must stay out of verified joins until resolved. Duplicate analytical keys or unexplained row multiplication fail the affected table's validation.

## Independent auction data

Keep the auction store independently usable by season and native Cricbuzz player ID. No auction build, validation or standalone query requires ESPN, the Player Master, or a minimum mapping percentage. Retain available Register IDs as optional evidence. Only combine sources on verified keys and disclose unmatched rows for combined questions. Do not attempt speculative name matching.

Defer Cricbuzz ball-by-ball research until after Phase 13 and a separate request. Verify ID compatibility with auction records before relying on it.

## Milestones

| Phase | Deliverable and evidence required |
|---|---|
| 0 · Audit | Complete. Preserve the inventory separately and use the verified counts as regression fixtures. |
| 1 · Foundation | Independent Git project, relative configuration, target dependency pins, shared assistant instructions and offline relocation tests. No cricket data required. |
| 2 · Ingestion | Offline framework implemented. Define provider adapters, source hashes, retrieval dates, immutable snapshots, retry handling and atomic activation. Prove that repeat imports are idempotent and a failed update leaves the prior release usable. Address Bash, curl, unzip, fcntl and symlink portability. |
| 3 · Cricsheet | Verified locally. Rebuild the pinned edition from its matching archive, event files and 19 frozen inputs in isolation. Preserve 4,353 overrides. Compare 18,845 matches and 10,476,440 delivery keys, match totals and Wankhede benchmark. Keep original values alongside normalised NULLs for textual nan. |
| 4 · Player Master | Verified locally. Use stable internal IDs with dated provider mappings, aliases, field provenance and manual overrides. Test the 125 ambiguous names. ESPN 1093631 was corroborated for Hamza Khan only. Exclude Babar Ali’s old link. Track DOB, role, styles, country, representation and eligibility separately. Verify missing fields from approved sources only. Keep Cricmetric recovery manual. |
| 5 · Tracking | Verified offline. Use the [trajectory data workflow](tracking.md) for cached and explicitly selected scorecards only. Maintain optional match-level candidates. No exhaustive delivery mapping or routine refresh. |
| 6 · Auction | Rebuild the root snapshot offline in isolation, compare tables in both directions and adapt the separate verification utility. Preserve price corrections, currencies, RTM, cap status and bid uncertainty. Verify 7,541 player-season keys and 13,754 bids. See [auction guide](auction.md). Keep annual additions manual and on request. |
| 7 · Metrics | Verified locally. Use the [shared SQL definitions and release catalog](metrics.md). Charge bat runs, wides and no-balls to bowlers. Count only credited wickets and handle both dismissal slots. Test aliases, exclusions, legal deliveries, phase boundaries and zero denominators. Generate schema and coverage descriptions from each installed release. |
| 8 · Skills | [Ten shared workflows](../skills/README.md) installed. Codex discovery and Gemini project instructions verified offline. Claude entry points checked statically. Live cross-harness behavior remains for the benchmark and independent trial. |
| 9 · Releases | [Release manager](releases.md) implemented. Record engine, schema, metric and data versions, input checksums, unresolved mappings and change reports. Demonstrate offline replay and rollback. |
| 10 · Setup | [Unified launcher](setup.md) and hashed dependency locks. Local clean-install checks cover optional enrichment, absent data, offline replay and corrupt inputs. |
| 10.5 · Manual updates | [On-demand acquisition](manual-updates.md), paired Cricsheet and player activation, dated reports, targeted tracking and reviewed IPL season imports. |
| 11 · Benchmark | [Benchmark v1](benchmark.md) includes 100 versioned questions. Offline checks validated 80 SQL answers and 20 judgement premises. Live harness comparison deferred by request. |
| 12 · Distribution | [Code-only checkout, private installer and standalone match export](distribution.md). Review provider terms, references and generated artifacts before sharing. Exclude personal settings, staging directories, private source material and historical clutter. |
| 13 · Independent trial | Use a clean machine without original folders. Verify offline local analysis, relocation, missing optional data, failed updates and results with Codex, Claude Code and another compatible harness. |

Phase 3 uses the [offline Cricsheet baseline](cricsheet.md). Phase 4 adds the [Player Master](players.md). The regular refresh scope will be Cricsheet plus ESPN. Keep Cricmetric manual, trajectory data imports targeted and IPL auctions annual on request. These defaults do not schedule jobs or grant network access.


## After Phase 13

Use the deep-dive research workflow to review bowling styles for players representing the configured top 15 countries with substantial delivery workloads. Agree on a workload threshold at that point. Prioritise missing and conflicting labels and check provider IDs, aliases and evidence by period. Keep source provenance and distinguish player style from individual ball variations. Obtain source approval before external research. This is a deferred review, not a scheduled job.
