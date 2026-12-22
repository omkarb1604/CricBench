"""Offline checkout validation. No database or network required."""
import json
import re
from pathlib import Path, PurePosixPath, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]


def check(root=ROOT):
    root = root.resolve()
    for folder in ("skills", "semantic_layer", "engine", "pipelines", "examples",
                   "data", "references", "outputs", "tests"):
        if not (root / folder).is_dir():
            raise ValueError(f"Missing folder {folder}")
    for file in ("README.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md",
                 "instructions/core.md", "docs/roadmap.md", "docs/baseline.md",
                 "requirements.txt"):
        if not (root / file).is_file():
            raise ValueError(f"Missing file {file}")
    version = (root / "VERSION").read_text().strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+(-[\w.-]+)?", version):
        raise ValueError("Invalid VERSION")
    config = json.loads((root / "config/project.json").read_text())
    paths = config["paths"]
    if set(paths) != {"sources", "canonical", "releases", "outputs"}:
        raise ValueError("Unexpected data layout")
    resolved = []
    for key, value in paths.items():
        if (not isinstance(value, str) or not value or PureWindowsPath(value).anchor
                or "\\" in value or ".." in PurePosixPath(value).parts):
            raise ValueError(f"Invalid relative path for {key}")
        path = (root / value).resolve()
        if root not in path.parents or any(
            p == path or p in path.parents or path in p.parents for p in resolved
        ):
            raise ValueError(f"Outside checkout or overlapping path for {key}")
        resolved.append(path)
    policy = config["coverage"]
    priorities = policy["priority_competitions"]
    if (not isinstance(priorities, list)
            or not all(isinstance(x, str) and x.strip() for x in priorities)
            or policy["report_all_competitions"] is not True
            or policy["missing_metadata_blocks_release"] is not False):
        raise ValueError("Invalid coverage policy")
    return version, resolved


if __name__ == "__main__":
    version, paths = check()
    print(f"CricBench {version} | Foundation OK | {len(paths)} local paths")
