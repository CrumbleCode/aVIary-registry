# Adding a mod to aVIary

Every mod in aVIary was looked at by a curator when it was added. This file says what gets in and how,
and how new versions follow.

## The easy way

Open an issue with the **Submit a mod** form. A bot drafts the entry as a pull request; a curator
checks it, tries it, fills in what the bot cannot know and merges it. Authors are never contacted by
the bot; curators may ask questions in the pull request.

## Admission rules

A mod is listed only if all of these hold:

1. **Open source.** The code is in a public repository on GitHub or git.gtahub.st and the release is
   built from it. A curator can make an exception for a well-known mod without public source; its
   description then says so.
2. **Licence.** An OSI licence (MIT, GPL, Apache, ...) is best. A public repo without a licence, or with
   "all rights reserved", is listed too: aVIary only links the author's own download and never
   re-hosts it. The entry's `license` then says `None given` or the author's terms.
3. **A download from the mod's own repo** on GitHub or git.gtahub.st: a release `.zip`, a single
   release file (a `.dll`, `.asi` or installer `.exe`), or (GitHub only) the source zip of a release tag. No external hosts, no passwords,
   no `.rar`/`.7z`. aVIary downloads exactly that file and checks its SHA-256.
4. **No game files**, nothing extracted from the game, no cracks or DRM work-arounds, and no
   runners, emulators or builds (also not bundled inside a mod or its launcher).
5. **No scripts, ever.** aVIary never places or runs `.bat`, `.cmd`, `.ps1` or similar. A mod's
   programs (`.exe`, such as a co-op launcher) are placed only by a rule marked `program`, and
   started only when the player presses the mod's button (`launch`). The `.js` of a web page that
   the mod shows itself (a phone app next to its `index.html`) is placed only by a rule marked
   `web`. A mod's own installer is used
   only when aVIary cannot place the files itself (for example because they go into the game folder);
   the installer must be able to take the mod out again.
6. **No malware signs.** New accounts with sudden stars, obfuscated loaders, telemetry without
   consent or code that downloads more code from anywhere but its own releases are refused.

## Submitting your own mod

Mod authors are welcome to add their own mod with a pull request (or the **Submit a mod** form).
Entries from outside the curators must fit aVIary's switch-on/switch-off model: only files that
aVIary places, so the mod can be switched on, off and removed in one click. CI refuses `program`
and `web` rules, `launch`, `installer` and `ini` in those pull requests; a curator adds those when needed.
A curator still reviews and tries every pull request before it is merged.

## Your own list

Anyone can run a list of their own (for a build, a theme or mods aVIary has not checked): a
repository in this format, published as a signed `index.json`. Players add it in aVIary under
Settings → Sources, with its link and public key. aVIary shows its mods as "not checked by aVIary".

## The entry

One file `mods/<id>.json` per mod. `registry-tools validate .` checks it; CI runs the same on every
pull request and downloads the archives the pull request changes.

| Field | What it is |
| --- | --- |
| `id` | lowercase, `a-z0-9-`, same as the file name |
| `kind` | `mod`, or `framework` for loaders other mods need (VISE, ViceHook) |
| `summary`, `how_to_use` | short, plain language, `en` required, `nl` welcome |
| `requires` | ids of helpers it needs, with an optional `min` version |
| `extensions` | ids of mods that add to this one (more buildings for VI Interiors). aVIary 0.1.14 and newer installs them along with it, each as a mod of its own that the player can switch off or remove. An extension `requires` the mod it belongs to |
| `replaces` | ids of older mods this one takes the place of. aVIary 0.1.20 and newer puts this mod in and takes the old ones out with the next update. Set every version of the old ones to `available: false`, and keep their files |
| `claims.files` | files only one enabled mod may own, e.g. `{exe}/xinput1_4.dll` |
| `versions[].asset` | release download URL (GitHub or git.gtahub.st), `sha256`, `size` |
| `versions[].install` | `from` glob in the zip -> `to` under `{mods}/` or `{exe}/`; `"program": true` lets a rule place `.exe` files; `"web": true` lets it place the `.js` of a phone app's web page |
| `versions[].self_updates` | files the mod replaces by itself with a newer version, e.g. `{mods}/sixm.dll`. aVIary 0.1.30 and newer then does not call them changed |
| `versions[].launch` | programs the player can start from aVIary: `from` (placed by a program rule) and a `label` |
| `versions[].provides` | curators only: a helper this version brings its own copy of, as `id`, the helper `version` it matches and the `plugins` folder it loads that helper's plugins from. VISE gives `{"id": "vicehook", "version": "0.17.0", "plugins": "{exe}/plugins/"}`: while VISE is on, aVIary puts the ViceHook mods' `{mods}` files in that folder and switches ViceHook itself off. A mod that needs a newer ViceHook than `version` cannot be installed beside it |
| `versions[].installer` | only when files cannot be placed: `file` (the `.exe`), `install_args`, `uninstall_args` or `uninstall_help`, and `placed`: files under `{mods}/` or `{exe}/` that exist only while the mod is installed (one is enough). aVIary looks for them after the installer closes, and asks the player when they are not given. Only name a file you have seen appear and go |
| `versions[].ini` | `key = value` lines a mod needs in another mod's ini (`file`, `section`, `key`, `value`); set while the mod is on, put back when it is off |
| `versions[].builds` | per build: `works`, `untested` or `broken` |
| `versions[].reviewed` | curator handle and date |
| `external_stats` | for a mod not on GitHub: `site`, `url`, `downloads`, `likes`, `checked` (popularity in the app) |

**Downloads from a project's own website.** When a project has no releases and publishes its builds
only at a fixed link on its own site, a curator lists that link in `sites.json` (`mod`, `url`, and a
`version` with `{stamp}`). The bot then downloads it every run and adds a new version when the file
changed. Only curators change `sites.json`; CI refuses it in other pull requests.

`{mods}` is the build's mods folder, `{exe}` the folder with the game program. Builds that keep the
game program in the game folder (Darner, VIctory) do not accept `{exe}` files at all.

## New versions

A bot looks for new releases every hour. A release goes into the list by itself, usually within about
an hour, when nothing but the version changed: it comes from the same repository, its files go to the
same places, it has no new files that no rule places, it passes every check and a virus scan (ClamAV)
finds nothing. No curator looks at such a version first. Keep the names in your zip the same from
release to release, and your updates will not have to wait.

Releases that a curator looked at and left out are in `left-out.txt`.

A curator looks first when the files changed, when a mod has programs, its own installer or extra
parts, when its repository moved or was made again, and for the mods in `manual-review.txt`.

Found a bad version? Curators take it out with the action **Pull a version** (Actions tab): it marks
the version unavailable, publishes the list and lets the mod's next versions wait for a curator.
Players who already have the version keep it until they remove it.

## Removing a mod

A mod is marked `available: false` (or removed) when its repo or release disappears, its licence
changes, or a problem is found. Ids go on `denylist.json` when a mod must never come back.

## Publishing

On merge, CI builds `index.json`, signs it with the aVIary key (a repository secret) and pushes it to
the `published` branch. The app trusts nothing that is not signed with that key.

## Popularity

The app shows how popular a mod is. For mods on GitHub or git.gtahub.st CI fills in downloads, stars and forks when it
builds the index. For a mod that lives elsewhere a curator copies the site's numbers into
`external_stats` with the date they were read.
