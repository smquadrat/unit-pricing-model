"""Print every worked example: quotes, value checks, price checks, the AI test,
the support example, the seat comparison and the buyer summaries."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unitpricing.__main__ import main  # noqa: E402

RUNS = [
    ["quote", "--scenario", "sdk_generator", "--tier", "Enterprise", "--add-on", "streaming"],
    ["value", "--scenario", "sdk_generator"],
    ["check", "--scenario", "sdk_generator"],
    ["sensitivity", "--scenario", "sdk_generator"],
    ["ai", "--scenario", "sdk_generator"],
    ["summary", "--scenario", "sdk_generator"],
    ["quote", "--scenario", "document_api"],
    ["value", "--scenario", "document_api"],
    ["check", "--scenario", "document_api"],
    ["sensitivity", "--scenario", "document_api"],
    ["summary", "--scenario", "document_api"],
    ["support"],
    ["compare", "--probes"],
]

if __name__ == "__main__":
    for args in RUNS:
        print(f"\n=== python -m unitpricing {' '.join(args)}\n")
        if main(args):
            sys.exit(1)
