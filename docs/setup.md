# Installing CricBench

Use a checkout with write access and CPython with venv and pip. Prefer CPython 3.12 with OpenSSL for optional HTTP collection. The locks target CPython 3.9–3.14 where all packages publish compatible wheels. Installation was exercised on Apple Silicon with Python 3.9 and 3.12. Windows and Linux need separate trials. On Windows substitute py -3.12 for python3.

## First run

From the project root, after approving access to PyPI and files.pythonhosted.org, run

```sh
python3 cricbench.py setup --online
python3 cricbench.py status
python3 cricbench.py test
```

Add --enrichment to setup for the optional HTTP client used by Register, ESPN and selected tracking requests. Setup never fetches cricket data. It creates .cricbench/venv, checks dependency compatibility, imports packages and verifies installed provider files. No shell activation is needed for launcher commands. Use .cricbench/venv/bin/python for analysis snippets and direct module commands, or .cricbench/venv/Scripts/python.exe on Windows. The older .venv is independent.

For an offline install, supply compatible wheels under .cricbench/wheels and run `python3 cricbench.py setup`. A successful online setup caches the selected wheels for the same Python ABI, platform and architecture. Include the optional wheels for offline --enrichment. Both requirements files pin direct and transitive dependencies and accepted PyPI wheel SHA-256 hashes. Missing or mismatched wheels fail installation. The interpreter and bundled pip must already be available. Code, wheels and private data packs are separate.

Re-running setup reuses its interpreter and installed packages. For a different interpreter or relocated project, move the old managed venv aside and run setup again. Keep the wheels. Do not distribute virtual environments.

## Verify and use data

| Command following `python3 cricbench.py` | Purpose |
| --- | --- |
| status | Check snapshot hashes, player parent and database access. Missing providers are optional. Integrity failures return a nonzero exit. |
| catalog --provider players | Inspect one installed schema and coverage. Omit the filter for all. |
| releases list | Find saved release IDs. |
| releases verify ID | Check a combined release against current code and data. |
| releases capture | Pin the current combination before or after a change. |
| refresh cricsheet --fetch | After approval, update Cricsheet and Player Master together. |
| refresh cricsheet | Verify and reuse the installed release offline. |
| refresh players | Replay retained player inputs against their matching parent. |
| refresh auction | Replay the annual archive on request. |
| refresh tracking | Rebuild from retained inputs or the staged tracking seed. |
| tracking plan --team India --months 6 | Plan targeted tracking locally. |
| test | Run offline regression tests. |

An empty checkout can pass setup without answering cricket questions. For first imports, see [Cricsheet](cricsheet.md), [players](players.md), [auction](auction.md) and [tracking](tracking.md). Use refresh cricsheet --inbox for the 22 staged files in data/inbox, refresh players --inbox for prepared data/player_inputs, and refresh auction --inbox for data/inbox/build_snapshot.zip. Tracking uses data/tracking_seed. Only players requires another provider. If the Cricsheet parent changes, regenerate matching player inputs before analysis.

## Updates and permissions

Refresh commands are offline by default. Use [manual updates](manual-updates.md) for Cricsheet, tracking and new IPL seasons. No scheduled jobs are included.

Only after explicit approval for both the Register and ESPN, use `python3 cricbench.py refresh players --fetch` with enrichment installed. This updates the local Register, builds lineups and resumes eligible ESPN lookups. Successful cached profiles and previous 404s are skipped. Review errors in data/player_inputs before retrying. For targeted tracking requests use tracking add as documented in the tracking guide, preview first and add --fetch only after approval. Avoid concurrent update runs. The full Cricsheet update activates its matching player release in the same transaction. Check status and capture a new release after successful validation. If a later step fails, check the active IDs before considering [rollback](releases.md).
