---
name: visualize
description: Create a standalone cricket chart, comparison graphic or annotated figure from verified data.
---

# Cricket charts

Read instructions/core.md from the CricBench root before acting.

Use the relevant analytical skill first. Identify the comparison and denominator. Choose sorted bars for ranking, dots for paired comparisons, lines for ordered time and small multiples for repeated splits. Use consistent scales and a zero baseline for magnitude bars. Directly label key values and distinguish unknowns from zeros.

Use a clear takeaway title, units, exposure, dates and source. Prefer a local PNG in outputs/ unless the user specifies another format. Use an available local renderer or generate SVG with the standard library when plotting packages are absent. No external assets are required.

Inspect the render at intended size when possible. Check clipping, contrast, label collisions and values against the query. Disclose if only structural checks were possible. Provide the SQL in the response.
