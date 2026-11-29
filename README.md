# EeveeSpotify Evolved — sideload source

An [AltStore / SideStore source](https://faq.altstore.io/developers/make-a-source) for
[EeveeSpotify Evolved](https://github.com/zbzxbg/EeveeSpotifyEvolved).

| Source | File | Build inside |
|---|---|---|
| Main | [`apps.json`](apps.json) | the unpatched IPA — free/enterprise certificate, SideStore, AltStore, Sideloadly, LiveContainer |
| Patched | [`apps-patched.json`](apps-patched.json) | the same build plus `zxPluginsInject.dylib` — TrollStore, or a re-signed install that breaks around login/keychain |

Landing page (GitHub Pages): <https://zbzxbg.github.io/EeveeSpotifyEvolved-AltSource/>

Both entries describe `com.spotify.client`, so a device can only have one of the two
installed at a time. The IPA itself is **not** hosted on GitHub: `downloadURL` points at
file storage outside it.

## Publishing a release

Actions → **Publish a build to the source** → *Run workflow*:

| Input | What goes there |
|---|---|
| `variant` | `plain` or `patched` — which file to update |
| `ipa_url` | direct link to the built `.ipa` (from the project's *Build IPA* workflows; upload the artefact somewhere that serves the file itself) |
| `marketing_version` | the tweak version, e.g. `2.5.0` |
| `notes` | what changed, plain text |
| `keep_url` | skips catbox and keeps `ipa_url` as the download link; the IPA must already be stamped |

The run stamps the IPA, uploads it, appends the version to the source and pushes the
JSON. GitHub Pages serves the result a minute later.

`CATBOX_USERHASH` is optional: without it the uploads are anonymous (fine, but they
cannot be deleted from the catbox account later).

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
