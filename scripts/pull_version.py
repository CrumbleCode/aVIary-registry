#!/usr/bin/env python3
"""Takes a version (or all of them) of a mod out of the list, and lets its next ones wait for a curator.

  scripts/pull_version.py <mod id> <version, or "all"> <reason>
"""
import re
import sys
from pathlib import Path

from registry import dump, load_mods, read_ids, write


def pull(entry, version):
    hit = [v for v in entry["versions"] if version in ("all", v["version"])]
    if not hit:
        sys.exit(f"{entry['id']} has no version {version}: {', '.join(v['version'] for v in entry['versions'])}")
    for v in hit:
        v["available"] = False


if __name__ == "__main__":
    mod, version, reason = sys.argv[1:4]
    entry = load_mods().get(mod)
    if not entry:
        sys.exit(f"no mod {mod}")
    pull(entry, version)
    write(f"mods/{mod}.json", dump(entry))
    if mod not in read_ids("manual-review.txt"):
        reason = re.sub(r"\s+", " ", reason).strip() or "no reason given"
        text = Path("manual-review.txt").read_text(encoding="utf-8").rstrip("\n")
        write("manual-review.txt", f"{text}\n# {version} was pulled: {reason}\n{mod}\n")
