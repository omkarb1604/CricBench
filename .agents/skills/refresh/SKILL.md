---
name: refresh
description: Run manual Cricsheet and ESPN refreshes with change reports or verify retained data offline.
---

# Cricket data updates

For setup, status and updates follow docs/setup.md and use python3 cricbench.py. Run direct Python snippets with the managed .cricbench/venv interpreter. Get approval before --online or --fetch.

Read instructions/core.md from the CricBench root before acting.

Follow docs/manual-updates.md. A normal update means python3 cricbench.py refresh cricsheet --fetch after approval for Cricsheet downloads, the Register and ESPN. Capture the starting release. Never substitute offline replay for a request to obtain new matches. Import trajectory data and auctions separately. Use the auction skill for annual imports and hawkeye-data-seek for targeted scorecards.

Check the dated change report, active pair, cutoff, removed positions and metadata gaps. Report failed sources immediately. On success capture the combined release and link the report even if the data is unchanged.
