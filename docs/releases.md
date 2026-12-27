# Reproducible releases

A provider snapshot records an individual import. A CricBench release pins the active provider snapshots together with their schema fingerprints, source and output SHA-256 checksums, import times, coverage policy, validation checks, DuckDB version, engine code and metric definitions. The private registry lives in data/releases/registry.sqlite. Git stores the implementation. Keep the registry, data/source and data/canonical together when backing up locally.

From the project root with the project Python environment, use the full IDs printed by these commands.

| Command following `python -B -m engine.releases` | Effect |
| --- | --- |
| capture | Verify all installed providers and save the current combination. Repeated captures return the same ID for identical manifests. |
| list | Show saved IDs and creation times. Current indicates matching pointers and code. Run verify to check the actual files. |
| show ID | Print the saved manifest, including provider reports and input fingerprints. Keep private. |
| verify ID | Check retained files, parent, policy, schema and version compatibility offline. |
| diff OLD NEW | Compare saved manifests. Changed file and relation lists include additions and removals. Count pairs are ordered old then new. |
| rollback ID | Verify the target and switch all active pointers in one SQLite transaction. |

Capture before an update and again after provider validation. Record the release ID and corresponding Git commit alongside any benchmark. If a provider changed independently, capture again before citing a combined release. An auction-only installation is valid. Player Master requires its matching Cricsheet snapshot and coverage policy. Fixture links for trajectory data remain provisional. An unresolved field or alias is reported without blocking capture.

## Replay an earlier question

Use replay to open an immutable provider without switching any active pointer. Supply the exact saved ID and one of cricsheet, players, tracking or auction. The default is cricsheet. The players connection includes the matching Cricsheet tables. Use the same SQL, dates and filters as the original answer.

```python
from engine.releases import replay

with replay(release_id, "players") as db:
    print(db.sql("select field, count(*) from missing_fields group by field order by field").fetchall())
```

For row-level review inspect identity_review, ambiguous_aliases and missing_fields on that connection. With trajectory data and Cricsheet installed, left join `fixtures` to `fixture_candidates` on `fixtures.match_id = fixture_candidates.tracking_match_id`. The trajectory data match ID keeps its existing SQL column name for compatibility. A candidate is a possible match only.

## Recovery boundaries

Replay reads retained databases offline. Rebuilding raw archives is a separate provider operation. If code or DuckDB versions differ, use the corresponding checkout and matching environment before replaying. Use show or diff to inspect historical metadata even then. Rollback requires the same provider set and changes only database pointers. Capture the current state first to preserve a return point. Reopen existing connections after switching. Never delete retained inputs or databases to roll back. A manifest alone cannot reconstruct deleted files. Hashes detect accidental changes and do not establish source authenticity.
