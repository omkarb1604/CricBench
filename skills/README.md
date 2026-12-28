# CricBench skills

Read instructions/core.md first. Choose by intent and combine relevant skills. For example, a chart of a player’s auction prices uses auction and visualize. A bowling split by player age uses analyze and players. Run commands at the project root with the project Python interpreter.

- [analyze](../.agents/skills/analyze/SKILL.md) — Compare cricket performances, rankings, splits and match outcomes with local Cricsheet SQL.
- [players](../.agents/skills/players/SKILL.md) — Resolve player identities, styles, ages, countries, roles and missing metadata in CricBench.
- [auction](../.agents/skills/auction/SKILL.md) — Analyze IPL auctions or update a season including bids, RTM, purses and rosters.
- [hawkeye-data-seek](../.agents/skills/hawkeye-data-seek/SKILL.md) — Answer cricket speed, pitch line, length and shot questions or plan targeted trajectory data imports.
- [tracking-fixtures](../.agents/skills/tracking-fixtures/SKILL.md) — Maintain the tracking scorecard inventory and plan approved feeds for selected matches.
- [refresh](../.agents/skills/refresh/SKILL.md) — Run manual Cricsheet and ESPN refreshes with change reports or verify retained data offline.
- [cricmetric-refresh](../.agents/skills/cricmetric-refresh/SKILL.md) — Review Cricmetric style recovery only when explicitly requested for missing player types.
- [deep-dive](../.agents/skills/deep-dive/SKILL.md) — Investigate cricket claims, historical context and statistical uncertainty beyond a simple lookup.
- [visualize](../.agents/skills/visualize/SKILL.md) — Create a standalone cricket chart, comparison graphic or annotated figure from verified data.
- [create-site](../.agents/skills/create-site/SKILL.md) — Build an interactive cricket dashboard or multi-chart story with filters and verified rates.
- [diagnose](../.agents/skills/diagnose/SKILL.md) — Diagnose missing databases, stale releases, setup failures, unexpected counts or inconsistent cricket answers.

## Using another assistant

Open the project root. Codex uses AGENTS.md and the definitions in .agents/skills. Claude Code uses CLAUDE.md and short .claude/skills entries pointing to those same definitions. Gemini CLI starts with GEMINI.md and follows this index. No global install is needed. If a client does not load project instructions, give it this opening prompt.

> Read instructions/core.md and skills/README.md in this checkout. Follow the linked workflow for my request. Show the SQL you run and report missing coverage.

A code-only checkout supports instruction discovery. Local queries require the relevant verified data packs and Python environment. Run the diagnose workflow when a provider is missing. The refresh workflow distinguishes manual updates from local replay. Cricmetric recovery prepares candidates for review. Chart rendering and site editing depend on the host. The visual workflows include local alternatives.

## Checking a change

Run python -B -m unittest discover -s tests from the project root. Keep the Claude frontmatter and index descriptions aligned with each canonical skill. Check discovery in a fresh session after moving a checkout.

| Example request | Expected workflows |
|---|---|
| Average IPL spin overs per innings at Wankhede | analyze |
| Plot pace by age on match day | hawkeye-data-seek, players, visualize, only with verified player links |
| Which purchases have no bid trail? | auction |
| Why does this release have fewer matches? | diagnose |
| Check the historical claim against published reports | deep-dive, analyze |
| Make an interactive batting dashboard | analyze, create-site |
| Update Cricsheet and ESPN | refresh |
| Review gaps using my Cricmetric exports | cricmetric-refresh |
