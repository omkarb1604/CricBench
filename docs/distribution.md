# Installing a private snapshot

Download or clone the code and open the project root in your assistant. Ask it to read instructions/core.md. Download the matching ZIP once from the owner and leave it compressed. Use Python 3.12. Setup needs approval to fetch pinned packages from PyPI. Installation and verification work offline after setup.

```sh
python3 cricbench.py setup --online --enrichment
python3 cricbench.py pack install "$HOME/Downloads/CricBench-data-5abe436e752c.zip"
python3 cricbench.py status
python3 cricbench.py benchmark verify
```

Substitute your actual download path. On Windows use py -3.12 and the full path to the ZIP. The [catalog](../distribution/catalog.json) pins the ZIP checksum. If verification fails, check the download and code version. Use a fresh checkout if a different release is already active. Never bypass checksum checks with a hash computed from an unknown download.

The installer verifies all four databases and their retained inputs, checks compatibility and activates the set together. You can now work offline. Keep the installed data directory. You can move the ZIP to backup storage. Follow [manual updates](manual-updates.md) for later downloads directly from providers, including targeted trajectory data imports and annual auction updates. No Drive sync or owner credentials are needed. Check provider access and terms before requesting updates.

## Preparing another release

Run `python3 cricbench.py pack build` after validating the active release. Keep the printed SHA-256 with the matching code version. Update the catalog and install example for the next release, or supply a trusted owner checksum via --sha256 for a custom build. Test in a clean checkout before sending. Each ZIP in outputs/distribution contains the current snapshots, including raw sources and auction rebuild scripts. Rebuilding the same release refuses to overwrite an existing ZIP.

Keep the complete archive restricted. Review each provider's terms before granting access. Private or noncommercial use alone does not establish permission to redistribute. Keep Drive URLs, raw files, references, credentials, generated reports and environments outside the public repository. Publish only a reviewed Git tree without private history.

For a separate standalone Cricsheet DuckDB export run `python3 cricbench.py pack build --matches`. Extract this export directly and retain its source notices. It omits enrichment, raw match archives, tracking and auction data. It cannot seed a full refresh. Credit [Cricsheet](https://cricsheet.org/downloads/) under [ODC-By](https://opendatacommons.org/licenses/by/1-0/).
