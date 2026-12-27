# Cricket accuracy benchmark v1.3

The 100 questions target release `ce2d293979bbe37976eeb6a85ddcd11103cbf8507a84b427e0005f8c8b11aa2d`. Version 1.3 updates trajectory data terminology and uses the same provider snapshots and answer checks as v1.2. Verification can use the saved v1.2 release to resolve those snapshots and check the v1.3 release ID in memory.

The benchmark incorporates the [bowling family corrections](metrics.md). Questions 1 and 2 reproduce the earlier recorded-style audit. Questions 3–10 use the reviewed cohort. Questions 11–14 use reviewed IPL subtypes. Version 1.2 introduced master-first profiles. Q011 excludes spin profiles with ambiguous subtypes. Version 1.1 changed Q013 and Q084 because Shreyas Iyer is classified as right-arm off spin.

| Section | Count | What offline verification establishes |
| --- | ---: | --- |
| Data | 27 | Counts, coverage and identity lookups match regression anchors or alternative queries |
| Calculation | 53 | Analysis SQL agrees with a second expression, aggregation or fixed reference |
| Judgement | 20 | The pinned data support each scenario’s premise. A model must still choose an answer |

## Run locally

From the checkout root use the managed Python environment.

```sh
python3 cricbench.py benchmark verify
python3 cricbench.py benchmark export
```

Verification checks release integrity, runs the queries and checks versioned answer fingerprints. The private outputs/benchmark/audit.json contains question text, analysis and reference SQL, expected results, and explanations for judgement cases. The public prompt format in outputs/benchmark/questions.json excludes the answer key, checks and SQL. Verification never calls a model. Two SQL paths over the same data can share source errors. These comparisons do not certify the upstream scorecards.

A code-only checkout can export the questions. Scoring needs the same release registry, retained files and compatible code. Benchmark questions, options and checks are versioned separately from active provider data. Do not change fingerprints to suppress a failure. Investigate any drift and version intentional changes separately.

## Later harness comparison

1. Use the same provider snapshots, project instructions, skills, environment and tool permissions for each run. Use `python3 cricbench.py benchmark verify` to check the pinned snapshots in the scoring checkout. Check that each evaluation workspace uses those snapshots for its ordinary analysis queries. Use a separate evaluation workspace with no access to benchmark source, private reports, fingerprints, audit logs or other submissions. Provide only the questions export and ordinary analysis tools. This repository itself contains the key.
2. Start fresh sessions. Record harness version, model, settings, date and tool limits. Do not use network research, refresh data or give corrective hints. Get separate permission before using any external model. Supply the question export with its JSON response instructions. Retain execution transcripts separately for reasoning and SQL review.
3. Save each response under a distinct filename locally. Each JSON object must copy version, release and suite from the export and include an answers object keyed by question ID. Supply numbers, ISO dates, ordered arrays for multi-part questions and a single uppercase letter for judgement. Omitted IDs count as misses.
4. Run the following in the evaluator checkout. The scorer reads JSON values only and never executes submitted SQL.

```sh
python3 cricbench.py benchmark compare outputs/codex.json outputs/claude.json outputs/gemini.json
```

The comparison file in outputs/benchmark gives counts by provider and question type, incorrect IDs and omissions. Each question earns one point only if the entire answer matches. Integer counts, dates and choices require exact answers. Fractional values allow absolute error up to 0.000051 to accommodate four-place rounding. Different releases, suite fingerprints, duplicate keys and unexpected IDs fail scoring. Review method quality separately. Do not claim live model accuracy from the offline checks.
