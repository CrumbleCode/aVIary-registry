#!/usr/bin/env python3
"""Fills in the popularity numbers that a new index.json misses from the one published before.

  scripts/keep_stats.py dist/index.json published.json
"""
import json
import sys
from pathlib import Path

NUMBERS = ("repo_created", "stars", "forks", "downloads")


def keep(new, old):
    before = {m["id"]: m for m in old["mods"]}
    for m in new["mods"]:
        for k in NUMBERS:
            value = before.get(m["id"], {}).get(k)
            if m.get(k) is None and value is not None:
                m[k] = value


if __name__ == "__main__":
    new, old = (json.loads(Path(p).read_text(encoding="utf-8")) for p in sys.argv[1:3])
    keep(new, old)
    Path(sys.argv[1]).write_text(json.dumps(new, indent=2, ensure_ascii=False), encoding="utf-8")
