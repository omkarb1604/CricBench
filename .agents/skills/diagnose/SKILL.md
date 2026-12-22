---
name: diagnose
description: Diagnose missing databases, stale releases, setup failures, unexpected counts or inconsistent cricket answers.
---

# CricBench diagnostics

For setup, status and updates follow docs/setup.md and use python3 cricbench.py. Run direct Python snippets with the managed .cricbench/venv interpreter. Get approval before --online or --fetch.

Read instructions/core.md from the CricBench root before acting.

Run python -B setup/check.py from the checkout root. Check the interpreter and requirements.txt. Run python -B -m semantic_layer with --provider cricsheet, players, tracking or auction to isolate the affected source. A code-only checkout has no private snapshots. Distinguish absence from a failed hash, a stale player parent and a valid empty cohort.

Use python -B -m semantic_layer.verify for scoring and innings consistency. For provider integrity use python -B -m pipelines.cricsheet --verify, python -B -m pipelines.players --verify, python -B -m pipelines.tracking verify or python -B -m pipelines.auction verify as appropriate.

For anomalous answers compare release IDs, dates, aliases, distinct keys, nulls and denominators at each join. Reconcile with a small independent total. Report the first failing check and safe recovery options from docs/ingestion.md. Do not silently rebuild, switch releases or fetch missing inputs.
