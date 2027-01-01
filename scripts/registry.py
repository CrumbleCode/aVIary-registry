"""What the registry's scripts share: reading and writing entries, and git."""
import json
import re
import subprocess
from pathlib import Path


def read_ids(path):
    """One id per line; lines starting with # and empty lines are skipped."""
    p = Path(path)
    if not p.exists():
        return set()
    lines = (line.strip() for line in p.read_text(encoding="utf-8").splitlines())
    return {line for line in lines if line and not line.startswith("#")}


def dump(entry):
    """An entry as registry-tools writes it."""
    return json.dumps(entry, indent=2, ensure_ascii=False) + "\n"


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def load_mods(folder="mods"):
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(folder).glob("*.json"))}


def github_repo(homepage):
    """("owner", "name") of a GitHub project link, else None."""
    m = re.match(r"^https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", homepage or "")
    return (m[1], m[2]) if m else None


def gtahub_repo(homepage):
    """("owner", "name") of a git.gtahub.st project link, else None."""
    m = re.match(r"^https://git\.gtahub\.st/([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", homepage or "")
    return (m[1], m[2]) if m else None


def git(*args, check=True):
    r = subprocess.run(["git", *args], capture_output=True, encoding="utf-8")
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout if r.returncode == 0 else None


def entry_at(commit, mod):
    text = git("show", f"{commit}:mods/{mod}.json", check=False)
    return json.loads(text) if text else None
