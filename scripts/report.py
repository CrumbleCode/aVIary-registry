#!/usr/bin/env python3
"""Writes what a curator still has to do, for the "Mod updates" issue. Empty when there is nothing.

  scripts/report.py --report versions.txt --results results.json --repo owner/name --branch yes|no
"""
import argparse
import json
import re
from pathlib import Path


def text(lines, results, repo, branch):
    published, held = set(results["published"]), dict(results["held"])
    mod = lambda line: re.split(r"[ :]", line, maxsplit=1)[0]
    lines = [line for line in lines if mod(line) not in published]
    added = {mod(line): line.split(": added ", 1)[1] for line in lines if ": added " in line}
    pictures = [line for line in lines if re.search(r": \d+ image\(s\)$", line)]
    away = [line for line in lines if line.endswith(": repo gone, marked unavailable")]
    curator = [line for line in lines if ": new release needs a curator" in line]
    files = [line for line in lines if ": new files are not" in line]
    out = []
    viruses = {m: w for m, w in held.items() if w.startswith("VIRUS SCAN")}
    if viruses:
        out += ["## Virus scan found something", "", "Not published. Look at these first:", ""]
        out += [f"- **{m}**: {w.removeprefix('VIRUS SCAN: ')}" for m, w in sorted(viruses.items())] + [""]
    if branch and (added or pictures or away):
        out += ["## Ready to review", "", "On the branch `bot/new-versions`:", ""]
        out += [f"- **Gone:** {mod(line)}" for line in away]
        out += [f"- {m} {v}: {held.get(m, 'not published yet, the next run tries again')}" for m, v in added.items()]
        out += [f"- {line}" for line in pictures]
        out += ["", f"**[Open the pull request](https://github.com/{repo}/compare/main...bot/new-versions?expand=1)**"
                " (CI checks every download).", ""]
    if files:
        out += ["### New files that no rule places", "", "Add a rule if the mod needs them:", ""]
        out += [f"- {line}" for line in files] + [""]
    if curator:
        out += ["## Needs a curator", ""] + [f"- {line}" for line in curator] + [""]
    return "\n".join(out)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    for name in ("--report", "--results", "--repo", "--branch"):
        a.add_argument(name, required=True)
    a = a.parse_args()
    results = Path(a.results)
    results = json.loads(results.read_text(encoding="utf-8")) if results.exists() else {"published": [], "held": {}}
    print(text(Path(a.report).read_text(encoding="utf-8").splitlines(), results, a.repo, a.branch == "yes"), end="")
