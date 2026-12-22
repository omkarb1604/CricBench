# CricBench

**Have a private data ZIP?** Follow the [one-time installation guide](docs/distribution.md) to install all four providers and enable independent refreshes.

See [manual updates and change reports](docs/manual-updates.md) for new matches, profiles, tracking tracking and IPL seasons.

A portable workspace for local cricket analysis. The current build includes Cricsheet, the Player Master, tracking tracking and independent IPL auctions with read-only DuckDB access. Private datasets and Python environments are excluded from Git. See [Cricsheet setup and queries](docs/cricsheet.md).

## Quick start

Use Python 3.12 and the [installation guide](docs/setup.md). With approval to download packages from PyPI, run

```sh
python3 cricbench.py setup --online
python3 cricbench.py status
python3 cricbench.py test
```

For offline setup with compatible wheels in .cricbench/wheels, omit --online. Add --enrichment for optional HTTP dependencies. Install private data separately. To check just the checkout structure with the standard library, run python3 -B setup/check.py.

## Where to start

- [100-question benchmark and offline scoring](docs/benchmark.md)

- [Releases, offline replay and rollback](docs/releases.md)

- [Assistant workflows and harness setup](skills/README.md)

- [Cricket metrics, SQL examples and live schema catalog](docs/metrics.md)

- [IPL auction tables and offline rebuild](docs/auction.md)
- [Targeted tracking tracking and interpretation notes](docs/tracking.md)
- [Player Master, identities, age and coverage](docs/players.md)

- [Ingestion interface and recovery](docs/ingestion.md)

- [Roadmap and release checks](docs/roadmap.md)
- [Phase 0 evidence](docs/baseline.md)
- [Shared assistant instructions](instructions/core.md)
- [Project paths and coverage priorities](config/project.json)

Paths resolve from this checkout. Runtime data, private references, output files and environments stay out of Git.
