# EeveeSpotify Evolved — sideload source

An [AltStore / SideStore source](https://faq.altstore.io/developers/make-a-source) for
[EeveeSpotify Evolved](https://github.com/zbzxbg/EeveeSpotifyEvolved).

| Source | File | Build inside | Use for |
|---|---|---|---|
| Plain | [`apps.json`](apps.json) | the unpatched IPA | TrollStore and LiveContainer |
| Patched | [`apps-patched.json`](apps-patched.json) | the same build plus `zxPluginsInject.dylib` | AltStore, SideStore, Sideloadly, and any free, paid or enterprise certificate |

The landing page's download buttons read `downloadURL` from the latest entry in these
manifests, so publishing a release does not require editing `index.html`.

Landing page (GitHub Pages): <https://zbzxbg.github.io/EeveeSpotifyEvolved-AltSource/>

Telegram channel (every release is posted as a file, sha256 in the caption):
<https://t.me/zbzxbg>

Both entries describe `com.spotify.client`, so a device can only have one of the two
installed at a time. The IPA itself is **not** hosted on GitHub: `downloadURL` points at
file storage outside it.

> **What this repository is.** Source metadata and the tooling that produces it: the two
> `apps.json` files, the app-entry templates, the landing page, and `scripts/`. The JSON
> is generated from a build by `scripts/altsource.py` — do not edit it by hand, the next
> publish rewrites it. The app itself lives in
> [zbzxbg/EeveeSpotifyEvolved](https://github.com/zbzxbg/EeveeSpotifyEvolved); issues,
> feature requests and bug reports belong there, not here.

## Publishing a release

The two IPAs come from the project's *Build IPA* workflows, which must be run on `main`
(so the tweak version matches the release) with `upload_method: filebin` — the artefact
needs to be reachable as a plain file, and downloading a workflow artefact through the API
needs a token this repository does not have.

There are two ways to turn those two files into a release.

### 1. The workflow (needs `workflow_dispatch`)

Actions → **Publish a build to the source** → *Run workflow*, once per variant:

| Input | What goes there |
|---|---|
| `variant` | `plain` or `patched` — which file to update |
| `ipa_url` | direct link to the built `.ipa` (a filebin link works: it serves the file to a non-browser User-Agent) |
| `marketing_version` | the tweak version, e.g. `2.5.0` |
| `notes` | what changed, plain text |
| `keep_url` | skips catbox and keeps `ipa_url` as the download link; the IPA must already be stamped |

The run stamps the IPA, uploads it, merges the version into the source and pushes the
JSON. GitHub Pages serves the result a minute later.

`CATBOX_USERHASH` is optional: without it the uploads are anonymous (fine, but they
cannot be deleted from the catbox account later).

### 2. Locally, without the GitHub API

Some networks cannot reach the Actions API at all (404 on `dispatches` while `git push`
still works). `scripts/publish_local.py` is the same pipeline on a machine:

```
python3 scripts/publish_local.py \
    --version 2.5.0 \
    --notes-file notes.txt \
    --plain-url   https://filebin.net/<bin>/EeveeSpotify-2.5.0-9.2.2-orion.ipa \
    --patched-url https://filebin.net/<bin>/EeveeSpotify-2.5.0-9.2.2-orion-patched.ipa \
    --push
```

It downloads (or takes local paths with `--plain-ipa` / `--patched-ipa`), stamps, uploads
to catbox, verifies the size catbox reports, merges the version, validates both sources and
— with `--push` — commits and pushes. Uploads are cached in `_build/catbox-uploads.json`,
so re-running the same release does not push 150 MB again. Omit one variant to publish
only the other.

### Posting to Telegram

With these repository secrets set, a publish also posts the IPA itself to the channel
(<https://t.me/zbzxbg>) — and the step is skipped when they are absent:

| secret | where it comes from |
|---|---|
| `TG_API_ID`, `TG_API_HASH` | an app at <https://my.telegram.org> → *API development tools* |
| `TG_BOT_TOKEN` | [@BotFather](https://t.me/BotFather); the bot must be an admin of the channel |
| `TG_CHAT_ID` | `@zbzxbg` |
| `TG_SESSION` | optional Telethon `StringSession`, saves one login per run |

The upload goes over **MTProto**, not the Bot API. The Bot API caps uploads at 50 MB, and
its "fetch this URL" mode is refused for both catbox and GitHub (only a handful of hosts
work), so a 150 MB IPA can only arrive over MTProto — which is also how the channel this
one replaces used to publish its builds. The caption is generated from the IPA (version,
base Spotify, `minOSVersion`, sha256, project link); release notes stay on GitHub.

Locally the same thing is `python3 scripts/publish_local.py … --tg`, which shells out to
`scripts/tg_upload.py` once per variant.

### Why the build number is rewritten

AltStore offers an update when the source's `version` or `buildVersion` differs from the
installed app, and it verifies both against the IPA during install. A tweak release keeps
Spotify's `9.2.2` as its version, so the build number is the only field that can move:
`stamp` sets it to *Spotify's build + the release number* and stores Spotify's original
in `EeveeSpotifySpotifyBuild`, which is what the debug log prints. Without that, every
release would look identical and no update would ever be offered.

### Editing by hand

`scripts/altsource.py` is the same file as
[`Scripts/altsource.py`](https://github.com/zbzxbg/EeveeSpotifyEvolved/blob/main/Scripts/altsource.py)
in the main repository — copy it here again when it changes there.

```
python3 scripts/altsource.py inspect   <ipa>            # what would be recorded
python3 scripts/altsource.py stamp     --ipa <ipa> --release-version 2.5.0
python3 scripts/altsource.py update    --source apps.json --template templates/plain.json \
                                      --ipa <ipa> --marketing-version 2.5.0 \
                                      --notes-file notes.txt --download-url <url>
python3 scripts/altsource.py validate  apps.json
```

Every value in the JSON that AltStore checks is read out of the IPA: the two version
strings, the size, the sha256, and the full entitlement / privacy list (`appPermissions`,
which AltStore compares against the download and refuses to install when something is
missing).
