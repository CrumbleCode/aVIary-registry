#!/usr/bin/env python3
"""Finds new versions of the listed mods, without looking at every mod in full each hour.

  scripts/find_updates.py --state state.json --published index.json --report versions.txt

1. Asks GitHub about 50 repositories at a time (one GraphQL question) which releases are newest, and
   git.gtahub.st about each of its repositories.
2. Runs `registry-tools versions` and `images` only for the mods where that answer, or the entry
   itself, is different from the last time nothing was left to do.
3. Marks mods whose repository is gone as unavailable, after asking a second time.

The entries in mods/ are changed in place. Every line of the report that is not about an older
version keeps the mod on the list for the next run.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from registry import dump, github_repo, gtahub_repo, load_mods, read_ids, write

BATCH = 50
GTAHUB = "https://git.gtahub.st/api/v1/repos/"
# Look again after this many days even when nothing seems to have changed (a picture in the README,
# a file added to an old release). Spread over the mods, so they do not all come back at once.
RECHECK_DAYS = (5, 10)
# Counts as "changed" for every mod when the way of checking changes.
RULES = os.environ.get("TOOLS_REV", "") + " 1"


def api(path, body=None):
    req = urllib.request.Request(
        "https://api.github.com/" + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
            "Accept": "application/vnd.github+json",
            "User-Agent": "aVIary-registry",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def question(repos):
    parts = [
        f"r{i}: repository(owner: {json.dumps(o)}, name: {json.dumps(n)}) {{"
        " nameWithOwner createdAt"
        " releases(first: 10, orderBy: {field: CREATED_AT, direction: DESC})"
        " { nodes { tagName isDraft isPrerelease publishedAt updatedAt } } }"
        for i, (o, n) in enumerate(repos)
    ]
    return "query {\n" + "\n".join(parts) + "\n}"


def read_answer(repos, answer):
    """{repo: facts}, with None for a repository GitHub does not find. Left out: no answer."""
    data = answer.get("data") or {}
    missing = {
        e["path"][0] for e in answer.get("errors") or [] if e.get("type") == "NOT_FOUND" and e.get("path")
    }
    out = {}
    for i, repo in enumerate(repos):
        facts = data.get(f"r{i}")
        if facts:
            out[repo] = facts
        elif f"r{i}" in missing:
            out[repo] = None
    return out


def ask_github(repos):
    out = {}
    for i in range(0, len(repos), BATCH):
        part = repos[i : i + BATCH]
        for attempt in range(3):
            try:
                got = read_answer(part, api("graphql", {"query": question(part)}))
                if got:
                    out.update(got)
                    break
            except (OSError, ValueError) as e:
                print(f"GitHub did not answer: {e}", file=sys.stderr)
            time.sleep(5 * (attempt + 1))
    return out


def plain(url):
    """Without the GitHub token: that only goes to GitHub."""
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "aVIary-registry"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def gtahub_facts(repo):
    """The same facts as GitHub gives; None for a repository that is not found, "" for no answer."""
    at = f"{GTAHUB}{repo[0]}/{repo[1]}"
    try:
        about = plain(at)
        releases = plain(at + "/releases?limit=10")
        return {
            "nameWithOwner": about["full_name"],
            "createdAt": about["created_at"],
            "releases": [
                [r["tag_name"], r["prerelease"], r["published_at"], len(r["assets"])] for r in releases
            ],
        }
    except urllib.error.HTTPError as e:
        return None if e.code in (404, 451) else ""
    except (OSError, ValueError, KeyError):
        return ""


def ask_gtahub(repos):
    with ThreadPoolExecutor(4) as pool:
        got = dict(zip(repos, pool.map(gtahub_facts, repos)))
    return {("gtahub", *repo): facts for repo, facts in got.items() if facts != ""}


def gone(repo):
    """Asked a second time, the plain way: deleted or private (404) or taken down (451)."""
    if repo[0] == "gtahub":
        time.sleep(2)
        return gtahub_facts(repo[1:]) is None
    try:
        api(f"repos/{repo[0]}/{repo[1]}")
    except urllib.error.HTTPError as e:
        return e.code in (404, 451)
    except (OSError, ValueError):
        pass
    return False


def fingerprint(entry, facts):
    text = json.dumps([RULES, entry, facts], sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def due(mod, seen, today):
    low, high = RECHECK_DAYS
    wait = low + int(hashlib.sha256(mod.encode()).hexdigest(), 16) % (high - low + 1)
    return (today - datetime.date.fromisoformat(seen)).days >= wait


def settled(lines):
    """Nothing left to do: no lines, or only about older versions and missing pictures."""
    return all(re.search(r": (skipped \(|no screenshots$)", line) for line in lines)


def wanted(line, left_out):
    """Not about a release that a curator left out on purpose (left-out.txt)."""
    return not any(line.startswith(f"{x}: ") for x in left_out)


def remade(facts, created):
    """Another repository under the same name: someone may have taken the name over."""
    when = datetime.datetime.fromisoformat
    return bool(facts and created and when(facts["createdAt"]) != when(created))


def tool(*args):
    r = subprocess.run(["registry-tools", *args], capture_output=True, encoding="utf-8")
    lines = [line for line in r.stdout.splitlines() if line.strip()]
    if r.returncode:
        lines.append(f"registry-tools {' '.join(args)}: {r.stderr.strip()}")
    return lines


def check(mod, entry, no_images):
    lines = []
    if not entry.get("images") and mod not in no_images:
        lines += tool("images", ".", "--id", mod)
    return lines + tool("versions", ".", "--max", "5", "--id", mod)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--state", required=True)
    a.add_argument("--published", required=True)
    a.add_argument("--report", required=True)
    a = a.parse_args()
    today = datetime.date.today()
    mods = load_mods()
    no_images = read_ids("no-images.txt")
    left_out = read_ids("left-out.txt")
    sites = {s["mod"] for s in json.loads(Path("sites.json").read_text(encoding="utf-8"))}
    state = json.loads(Path(a.state).read_text()) if Path(a.state).exists() else {}
    created = {}
    if Path(a.published).exists():
        index = json.loads(Path(a.published).read_text(encoding="utf-8"))
        created = {m["id"]: m.get("repo_created") for m in index["mods"]}

    repos = {m: github_repo(e["homepage"]) for m, e in mods.items() if m not in sites}
    facts = ask_github(sorted({r for r in repos.values() if r}))
    gtahub = {m: gtahub_repo(e["homepage"]) for m, e in mods.items() if m not in sites}
    facts |= ask_gtahub(sorted({r for r in gtahub.values() if r}))
    repos |= {m: ("gtahub", *r) for m, r in gtahub.items() if r}

    report, todo, kept, prints = [], [], {}, {}
    for mod, entry in mods.items():
        repo = repos.get(mod)
        listed = any(v.get("available", True) for v in entry["versions"])
        if repo and repo in facts and facts[repo] is None:
            if listed and gone(repo):
                for v in entry["versions"]:
                    v["available"] = False
                write(f"mods/{mod}.json", dump(entry))
                report.append(f"{mod}: repo gone, marked unavailable")
            continue
        if repo in facts and remade(facts[repo], created.get(mod)):
            report.append(
                f"{mod}: new release needs a curator (its repository was made again on "
                f"{facts[repo]['createdAt'][:10]}: is it still the same maker?)"
            )
            continue
        # Without an answer, and for a fixed link on a website: always look.
        if repo in facts:
            prints[mod] = fingerprint(entry, facts[repo])
            old = state.get(mod)
            if old and old["print"] == prints[mod] and not due(mod, old["seen"], today):
                kept[mod] = old
                continue
        todo.append(mod)

    print(f"{len(mods)} mods, {len(todo)} to look at", file=sys.stderr)
    with ThreadPoolExecutor(6) as pool:
        for mod, lines in zip(todo, pool.map(lambda m: check(m, mods[m], no_images), todo)):
            if any(line.startswith("registry-tools ") for line in lines):
                sys.exit("\n".join(lines))  # the tool itself does not work: say so, change nothing
            lines = [line for line in lines if wanted(line, left_out)]
            report += [line for line in lines if not line.endswith(": no screenshots")]
            if mod in prints and settled(lines):
                kept[mod] = {"print": prints[mod], "seen": today.isoformat()}

    write(a.report, "".join(line + "\n" for line in report))
    write(a.state, json.dumps(kept, indent=0, sort_keys=True))


if __name__ == "__main__":
    main()
