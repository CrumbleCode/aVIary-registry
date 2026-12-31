#!/usr/bin/env bash
# Puts new versions of the mods in auto-publish.txt on main, when nothing but the version changed.
#   scripts/auto-publish.sh <commit the check started from> <commit with the new versions> [main] [versions.txt]
# versions.txt: what `registry-tools versions` said, for the files that no rule places.
# Run on a clean checkout. Leaves a commit on the branch `auto-publish` when there is something to
# push, and prints the ids. Everything it refuses stays on bot/new-versions for a curator.
set -euo pipefail
base=$1 new=$2 main=${3:-origin/main} report=${4:-versions.txt}
ids=$(grep -vE '^(#|$)' auto-publish.txt | tr -d '\r')
git checkout -q -B auto-publish "$main"
done_ids=()
tmp=$(mktemp -d)
for id in $ids; do
  f="mods/$id.json"
  git diff --quiet "$main" "$new" -- "$f" && continue
  # Changed on main since the check started: the next run looks again.
  git diff --quiet "$base" "$main" -- "$f" || { echo "$id: changed on main meanwhile" >&2; continue; }
  git show "$main:$f" > "$tmp/old.json"
  git show "$new:$f" > "$tmp/new.json"
  url=$(jq -r --arg id "$id" '.[] | select(.mod == $id) | .url' sites.json | tr -d '\r')
  community=(--community)
  if [ -z "$url" ]; then
    # From the releases of its own GitHub repository.
    home=$(jq -r '.homepage' "$tmp/old.json" | tr -d '\r')
    [[ $home =~ ^https://github\.com/[^/]+/[^/]+$ ]] || { echo "$id: not in sites.json or on GitHub" >&2; continue; }
    # A new file may be one the mod cannot do without (vise_table_merge.dll in VISE 1.2.5).
    [ -s "$report" ] || { echo "$id: no report of the new files" >&2; continue; }
    if grep -qE "^$id [^ ]+: new files are not" "$report"; then
      echo "$id: new files that no rule places, left for a curator" >&2; continue
    fi
    # What only curators may write (a helper's `provides`) is the same as in the last version, below.
    community=()
  fi
  # The same entry; the known versions the same, apart from being marked unavailable; the new ones
  # from the fixed link or the repository's releases, placed exactly as the last known version (a
  # folder in the archive may have the version in its name).
  ok=$(jq -n --arg url "$url" --slurpfile o "$tmp/old.json" --slurpfile n "$tmp/new.json" '
    ($o[0]) as $o | ($n[0]) as $n | ($o.versions | length) as $c | ($o.versions[-1]) as $last |
    def bare: del(.available);
    def rules: .version as $v | [.install[] | .from |= (split($v) | join("{version}"))];
    ($o | del(.versions)) == ($n | del(.versions))
    and ($n.versions | length) > $c
    and ([$o.versions[] | bare] == [$n.versions[:$c][] | bare])
    and ([range($c)] | all(. as $i | $o.versions[$i].available != false or $n.versions[$i].available == false))
    and ($n.versions[$c:] | all(
      (if $url == "" then (.asset.url | startswith($o.homepage + "/releases/download/")) else .asset.url == $url end)
      and rules == ($last | rules)
      and .keep_on_update == $last.keep_on_update
      and .provides == $last.provides
      and .ini == $last.ini
      and ((keys - ["version", "released", "asset", "builds", "install", "keep_on_update", "changelog", "available", "provides", "ini"]) == [])))')
  [ "${ok%$'\r'}" = true ] || { echo "$id: more changed than the version, left for a curator" >&2; continue; }
  git checkout -q "$new" -- "$f"
  # Downloads the file and checks it; for a mod from a website against the rules for outside pull
  # requests: files only.
  if registry-tools validate . --download --only "$f" ${community[@]+"${community[@]}"} >&2; then
    done_ids+=("$id")
  else
    git checkout -q "$main" -- "$f"
  fi
done
[ ${#done_ids[@]} -gt 0 ] || exit 0
git commit -q -m "New version of ${done_ids[*]} (published by itself, see auto-publish.txt)"
echo "${done_ids[*]}"
