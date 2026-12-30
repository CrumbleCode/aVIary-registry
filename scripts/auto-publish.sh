#!/usr/bin/env bash
# Puts new versions of the mods in auto-publish.txt on main, when nothing but the version changed.
#   scripts/auto-publish.sh <commit the check started from> <commit with the new versions> [main]
# Run on a clean checkout. Leaves a commit on the branch `auto-publish` when there is something to
# push, and prints the ids. Everything it refuses stays on bot/new-versions for a curator.
set -euo pipefail
base=$1 new=$2 main=${3:-origin/main}
ids=$(grep -vE '^(#|$)' auto-publish.txt | tr -d '\r')
git checkout -q -B auto-publish "$main"
done_ids=()
tmp=$(mktemp -d)
for id in $ids; do
  f="mods/$id.json"
  git diff --quiet "$main" "$new" -- "$f" && continue
  # Changed on main since the check started: the next run looks again.
  git diff --quiet "$base" "$main" -- "$f" || { echo "$id: changed on main meanwhile" >&2; continue; }
  url=$(jq -r --arg id "$id" '.[] | select(.mod == $id) | .url' sites.json | tr -d '\r')
  [ -n "$url" ] || { echo "$id: not in sites.json" >&2; continue; }
  # The same entry; the known versions the same, apart from being marked unavailable; the new ones
  # from the fixed link, placed exactly as the last known version.
  git show "$main:$f" > "$tmp/old.json"
  git show "$new:$f" > "$tmp/new.json"
  ok=$(jq -n --arg url "$url" --slurpfile o "$tmp/old.json" --slurpfile n "$tmp/new.json" '
    ($o[0]) as $o | ($n[0]) as $n | ($o.versions | length) as $c |
    def bare: del(.available);
    ($o | del(.versions)) == ($n | del(.versions))
    and ($n.versions | length) > $c
    and ([$o.versions[] | bare] == [$n.versions[:$c][] | bare])
    and ([range($c)] | all(. as $i | $o.versions[$i].available != false or $n.versions[$i].available == false))
    and ($n.versions[$c:] | all(
      .asset.url == $url
      and .install == $o.versions[-1].install
      and ((keys - ["version", "released", "asset", "builds", "install", "keep_on_update", "changelog", "available"]) == [])))')
  [ "${ok%$'\r'}" = true ] || { echo "$id: more changed than the version, left for a curator" >&2; continue; }
  git checkout -q "$new" -- "$f"
  # Downloads the file and checks it against the rules for outside pull requests: files only.
  if registry-tools validate . --download --only "$f" --community >&2; then
    done_ids+=("$id")
  else
    git checkout -q "$main" -- "$f"
  fi
done
[ ${#done_ids[@]} -gt 0 ] || exit 0
git commit -q -m "New version of ${done_ids[*]} (published by itself, see auto-publish.txt)"
echo "${done_ids[*]}"
