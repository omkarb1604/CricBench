---
name: hawkeye-data-seek
description: Answer cricket speed, pitch line, length and shot questions or plan targeted trajectory data imports.
---

# Trajectory data

Read instructions/core.md from the CricBench root before acting.

Read docs/tracking.md. Open pipelines.tracking.connect(). Check coverage and match_coverage by edition and innings. Use (match_id, innings, Id) once per delivery and resolve Bowler_Name to Bowler. For a speed threshold use screened_balls, count known speeds as the denominator, state screening and separately count missing and suspect values. Above means strictly greater.

Use release_side(p3, bowling_arm) with verified arm. Keep P4 unresolved and partial_pitch_review separate. Do not treat grid movement as physical swing. Four-token strings lack pitch coordinates. Report shot coverage separately.

For recent team T20Is plan locally first, for example python -B -m pipelines.tracking plan --team India --months 6. Report cutoff, provisional matches and cached IDs. Ask before opening results pages or fetching selected feeds. Preview add with explicit scorecard URLs and edition, state request count and only use --fetch within approval. Stop on errors. Verify after acquisition.
