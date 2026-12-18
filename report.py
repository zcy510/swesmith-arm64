"""Summarise build results (result.json files) into a markdown table.

    python3 report.py <results_dir> [> report.md]

A build "matches x86" when pytest collects the same number of tests on arm64 as in
the original x86 image.
"""

import json
import re
import sys
from pathlib import Path


def n_collected(s):
    m = re.search(r"(\d+) tests? collected", s or "")
    if m:
        return int(m.group(1))
    m = re.match(r"\s*(\d+)\s*$", s or "")  # 'collected N items' variants are rare
    return int(m.group(1)) if m else None


def main():
    rows = [json.loads(p.read_text()) for p in sorted(Path(sys.argv[1]).rglob("result.json"))]
    status = {"match": 0, "differs": 0, "build_failed": 0, "export_failed": 0}
    lines = []
    for r in rows:
        x, a = n_collected(r.get("x86_collect")), n_collected(r.get("arm64_collect"))
        if not r.get("export_ok"):
            st = "export_failed"
        elif not r.get("build_ok"):
            st = "build_failed"
        elif x is not None and x == a:
            st = "match"
        else:
            st = "differs"
        status[st] += 1
        icon = {"match": "✅", "differs": "⚠️", "build_failed": "❌", "export_failed": "❌"}[st]
        lines.append(
            f"| {icon} {r['repo']} | {st} | {x} | {a} | {r.get('n_pin_changes', '')} | "
            f"{r.get('n_skipped', '')} | {'yes' if r.get('pushed') else 'no'} |"
        )
    total = len(rows)
    print(f"## arm64 SWE-smith build report: {total} repos\n")
    print(", ".join(f"**{k}**: {v}" for k, v in status.items()) + "\n")
    print("match = arm64 image collects the same number of tests as x86.\n")
    print("| repo | status | x86 tests | arm64 tests | pins changed | pkgs skipped | pushed |")
    print("|---|---|---|---|---|---|---|")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
