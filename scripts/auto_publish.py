#!/usr/bin/env python3
"""Puts new versions on main without a curator, when nothing but the version changed.

  scripts/auto_publish.py --base <checked commit> --new <commit with the new versions>
                          [--main origin/main] --report versions.txt --out results.json

A new version goes by itself when all of this holds:
- the mod is not in manual-review.txt and has no programs, installer or extra parts;
- the file comes from the mod's own repository, or from its fixed link in sites.json;
- the files go to the same places as in a version a curator has seen, and the release has no new
  files that no rule places;
- it downloads, passes every check of registry-tools, and the virus scan finds nothing.
Only the versions are taken over: other changes to the entry (pictures) stay for a curator.

Run on a clean checkout. Leaves a commit on the branch `auto-publish` when there is something to
push. results.json says what was published, and why the rest was not.
"""
import argparse
import copy
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from registry import dump, entry_at, git, github_repo, gtahub_repo, read_ids, write

# Everything else in a version (launch, installer, extras) is for curators.
PLAIN = {
    "version", "released", "asset", "builds", "install", "keep_on_update", "changelog", "available",
    "provides", "ini", "self_updates",
}


def rules(v):
    """Where the files go. A folder in the archive may have the version in its name."""
    return [{**r, "from": r["from"].replace(v["version"], "{version}")} for r in v["install"]]


def placement(v):
    return [rules(v), v.get("keep_on_update"), v.get("provides"), v.get("ini"), v.get("self_updates")]


def without_available(v):
    return {k: x for k, x in v.items() if k != "available"}


def refuse(old, new, site, warnings):
    """Why these new versions need a curator, or None. `site` is the mod's link in sites.json."""
    n = len(old["versions"])
    added = new["versions"][n:]
    known = list(zip(old["versions"], new["versions"]))
    if not added or any(without_available(o) != without_available(v) for o, v in known):
        return "versions that were already listed changed"
    if any(not o.get("available", True) and v.get("available", True) for o, v in known):
        return "a version that was taken out came back"
    if not (site or github_repo(old["homepage"]) or gtahub_repo(old["homepage"])):
        return "not from a repository or a link in sites.json"
    home = old["homepage"].rstrip("/").removesuffix(".git")
    for v in added:
        name = v["version"]
        url = v["asset"]["url"]
        own = (home + "/releases/download/", home + "/archive/refs/tags/")
        if url != site if site else not url.lower().startswith(tuple(o.lower() for o in own)):
            return f"{name} comes from another address"
        if set(v) - PLAIN:
            return f"{name} has {', '.join(sorted(set(v) - PLAIN))}"
        if any(r.get("program") for r in v["install"]):
            return f"{name} has programs"
        if not any(placement(v) == placement(o) for o in old["versions"]):
            return f"{name} places its files differently"
    # A fixed link has one file at a time: waiting would leave players without any.
    if not site:
        for line in warnings:
            if "new files are not" in line or "needs a curator" in line:
                return line.split(": ", 1)[-1]
    return None


def taken_over(old, new):
    """The old entry with the new versions, and nothing else of the new entry."""
    return {k: new["versions"] if k == "versions" else x for k, x in old.items()}


def fetch(entry, added, folder):
    for i, v in enumerate(added):
        path = Path(folder) / f"{entry['id']}-{i}"
        req = urllib.request.Request(v["asset"]["url"], headers={"User-Agent": "aVIary-registry"})
        sha = hashlib.sha256()
        with urllib.request.urlopen(req, timeout=120) as r, open(path, "wb") as f:
            while block := r.read(1 << 20):
                sha.update(block)
                f.write(block)
        if sha.hexdigest() != v["asset"]["sha256"]:
            raise ValueError(f"{v['version']} changed since it was checked")


def scan(folder):
    """{file name: what was found}. Raises when the scan did not work."""
    r = subprocess.run(["bash", "scripts/scan.sh", str(folder)], capture_output=True, encoding="utf-8")
    print(r.stdout, r.stderr, file=sys.stderr)
    found = {}
    for line in r.stdout.splitlines():
        if m := re.match(r"^(.*): (.+) FOUND$", line):
            found[Path(m[1].split("!")[0]).name] = m[2]
    if r.returncode not in (0, 1) or (r.returncode == 1) != bool(found):
        raise RuntimeError("the virus scan did not work")
    return found


def validate(ids, *more):
    """Ids that registry-tools refuses, with the reason."""
    args = ["registry-tools", "validate", ".", *more]
    for i in ids:
        args += ["--only", f"mods/{i}.json"]
    r = subprocess.run(args, capture_output=True, encoding="utf-8")
    bad, at = {}, None
    for line in r.stdout.splitlines():
        if m := re.match(r"^mods/([a-z0-9-]+)\.json:$", line):
            at = m[1]
        elif at and line.startswith("  - "):
            bad.setdefault(at, line[4:])
    if r.returncode and not bad:
        raise RuntimeError(f"registry-tools validate: {r.stdout} {r.stderr}")
    return bad


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--base", required=True)
    a.add_argument("--new", required=True)
    a.add_argument("--main", default="origin/main")
    a.add_argument("--report", required=True)
    a.add_argument("--out", required=True)
    a = a.parse_args()
    report = Path(a.report).read_text(encoding="utf-8").splitlines()
    sites = {s["mod"]: s["url"] for s in json.loads(Path("sites.json").read_text(encoding="utf-8"))}
    git("checkout", "-q", "-B", "auto-publish", a.main)
    manual = read_ids("manual-review.txt")

    held, ready = {}, {}
    for path in git("diff", "--name-only", "--diff-filter=M", a.base, a.new, "--", "mods").splitlines():
        mod = Path(path).stem
        old, new = entry_at(a.main, mod), entry_at(a.new, mod)
        if not old or git("diff", "--name-only", a.base, a.main, "--", path):
            continue  # changed on main since the check started: the next run looks again
        if len(new["versions"]) <= len(old["versions"]):
            continue  # only pictures, or a repository that is gone
        if mod in manual:
            held[mod] = "in manual-review.txt"
            continue
        about = [line for line in report if re.match(rf"^{re.escape(mod)}[ :]", line)]
        if why := refuse(old, new, sites.get(mod), about):
            held[mod] = why
        else:
            ready[mod] = (old, taken_over(old, new))

    with tempfile.TemporaryDirectory() as tmp:
        for mod, (old, new) in list(ready.items()):
            try:
                fetch(new, new["versions"][len(old["versions"]):], tmp)
            except (OSError, ValueError) as e:
                held[mod] = f"the download failed: {e}"
                del ready[mod]
        if ready:
            for name, virus in scan(tmp).items():
                mod = name.rsplit("-", 1)[0]
                held[mod] = f"VIRUS SCAN: {virus}"
                ready.pop(mod, None)

    # Download and check the new versions only: an older release that its maker deleted is no reason
    # to hold back a new one. A file from a website is held to the rules for outside pull requests.
    for mod, (old, new) in ready.items():
        only_new = copy.deepcopy(new)
        for v in only_new["versions"][: len(old["versions"])]:
            v["available"] = False
        write(f"mods/{mod}.json", dump(only_new))
    for group, more in (
        ([m for m in ready if m not in sites], []),
        ([m for m in ready if m in sites], ["--community"]),
    ):
        if group:
            held.update(validate(group, "--download", *more))
    ready = {m: x for m, x in ready.items() if m not in held}
    git("checkout", "-q", "--", "mods")
    for mod, (_, new) in ready.items():
        write(f"mods/{mod}.json", dump(new))
    for mod, why in validate([]).items():
        if mod not in ready:
            raise RuntimeError(f"{mod} on main is not valid: {why}")
        held[mod] = why
        del ready[mod]
        git("checkout", "-q", "--", f"mods/{mod}.json")
    if ready:
        names = ", ".join(ready) if len(ready) <= 5 else f"{len(ready)} mods"
        git("add", "mods")
        git("commit", "-q", "-m", f"New versions of {names} (published by itself)\n\n" + "\n".join(
            f"{m} {', '.join(v['version'] for v in n['versions'][len(o['versions']):])}"
            for m, (o, n) in ready.items()
        ))
    write(a.out, json.dumps({"published": sorted(ready), "held": held}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
