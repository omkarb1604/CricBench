# Offline ingestion

The Phase 2 store manages one active snapshot per provider. Use separate provider IDs for editions that should update independently. No live connectors are installed. The framework uses Python 3.9+ standard libraries, including sqlite3 for a small local registry. Analytical databases remain independent.

## Try it

Run `python3 -B -m unittest discover -s tests -v` in the checkout. Synthetic CSV and ZIP fixtures live in temporary folders inside the project. The tests require no downloads.

For an approved local bundle, place files in a private folder under data and use a trusted SHA-256 for every input. The following example assumes a CSV with a unique id column and a checksum from a separate trusted manifest.

```python
from pipelines.ingest import ROOT, Store
from pipelines.local import LocalBundle

store = Store()
bundle = LocalBundle("example", ROOT / "data/inbox",
                     {"players.csv": expected_sha256}, {"players.csv": ["id"]})
release = store.ingest(bundle)
print(release["id"], release["checks"])
print(store.folder(release), store.folder(release, raw=True))
```

Use `store.current("example")` to verify both file sets and obtain the active manifest. Save the returned ID before updating. Use `store.history("example")` for IDs newest creation first and `store.activate("example", saved_id)` to verify and roll back. An unchanged import reuses the existing snapshot, including after rollback. Timestamps refer to first successful acquisition and validation of that version. Missing releases raise LookupError.

## Adding a provider

Implement the Adapter protocol in pipelines/ingest.py. Use a stable provider ID. Bump revision whenever transformation rules, validation, parameters or dependencies change. Revision, engine version, provider, source labels and input hashes identify repeat imports. Use safe source labels without credentials, machine paths or expiring tokens.

1. acquire writes a complete set of files in the provided staging folder. Return a mapping from each relative POSIX filename to its origin. Only raise TransientError for temporary acquisition failures. Each retry starts in a fresh directory, with exponential delays and three attempts by default.
2. build reads staged sources without modifying them and writes self-contained outputs. Validate external data and close all writers before returning.
3. validate raises on integrity failure and returns a nonempty JSON object containing observed counts and coverage gaps. Use provider-specific rules. The generic local adapter copies files unchanged, checks supplied hashes, ZIP integrity and CSV keys. It does not reconcile repeated trajectory data rows or validate cricket semantics.

## Storage and recovery

Sources and outputs are separate directories named by inventory hash. They are append-only by convention. The store checks hashes on read and never overwrites a published directory. External edits can still damage files. Keep independent backups. The registry in data/releases stores manifests and active IDs in one SQLite transaction. Writers are serialised. Readers can use the previous version while an update builds. A failed transaction can leave unreferenced content directories that a retry verifies before reuse. No automatic deletion occurs.

Copy all three configured data directories together with writers stopped when moving a populated checkout. Cross-provider releases and dependency locking are later work. Tests cover application failures on the local filesystem, not power cuts or network shares.
