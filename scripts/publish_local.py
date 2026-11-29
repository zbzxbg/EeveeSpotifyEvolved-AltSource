#!/usr/bin/env python3
r"""Publish one release to both sources, without the GitHub API.

The `Publish a build to the source` workflow is the normal path, but it needs
`workflow_dispatch`, which is not reachable from every network (the environment
this was written in gets a 404 from the Actions endpoints while `git push`
still works). This script is the same pipeline on a local machine:

    1. take the built IPAs (local files, or URLs - filebin only serves the file
       itself to a non-browser User-Agent, which this handles);
    2. stamp each one with a CFBundleVersion that moves with the release, so
       AltStore and SideStore see the next release as an update;
    3. upload to catbox and verify the size it reports;
    4. merge the version into apps.json / apps-patched.json, seeding the app
       entry from templates/ on the first publish;
    5. validate both sources, and with --push commit and push them.

Uploads are cached in <workdir>/catbox-uploads.json, so re-running the same
release does not upload 150 MB again.

    python3 scripts/publish_local.py \
        --version 2.5.0 \
        --notes-file /path/to/notes.txt \
        --plain-url https://filebin.net/.../EeveeSpotify-2.5.0-9.2.2-orion.ipa \
        --patched-url https://filebin.net/.../EeveeSpotify-2.5.0-9.2.2-orion-patched.ipa \
        --push
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "altsource.py"
PROXY = ("127.0.0.1", 7897)

VARIANTS = {
    "plain": (ROOT / "apps.json", ROOT / "templates" / "plain.json"),
    "patched": (ROOT / "apps-patched.json", ROOT / "templates" / "patched.json"),
}


def log(message: str) -> None:
    print(message, flush=True)


def download(url: str, dest: pathlib.Path) -> pathlib.Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "curl/8.4.0", "Accept": "*/*"})
    with urllib.request.urlopen(request, timeout=1800) as response, dest.open("wb") as handle:
        head = response.read(4)
        if head[:2] != b"PK":
            raise SystemExit(f"{url} did not return the IPA itself (started with {head!r})")
        handle.write(head)
        total = len(head)
        while True:
            chunk = response.read(4 * 1024 * 1024)
            if not chunk:
                break
            handle.write(chunk)
            total += len(chunk)
    log(f"  downloaded {dest.name}: {total} bytes")
    return dest


def upload(path: pathlib.Path) -> str:
    boundary = "----eevee" + str(int(time.time() * 1000))
    head = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="reqtype"\r\n\r\n'
        "fileupload\r\n"
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="fileToUpload"; filename="{path.name}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    size = path.stat().st_size

    connection = http.client.HTTPSConnection(PROXY[0], PROXY[1], timeout=1800)
    connection.set_tunnel("catbox.moe", 443)
    connection.connect()
    try:
        connection.putrequest("POST", "/user/api.php")
        connection.putheader("Content-Type", f"multipart/form-data; boundary={boundary}")
        connection.putheader("Content-Length", str(len(head) + size + len(tail)))
        connection.putheader("User-Agent", "curl/8.4.0")
        connection.endheaders()
        connection.send(head)
        sent = 0
        with path.open("rb") as handle:
            while True:
                chunk = handle.read(4 * 1024 * 1024)
                if not chunk:
                    break
                connection.send(chunk)
                sent += len(chunk)
                log(f"  uploaded {sent / 1048576:.0f} / {size / 1048576:.0f} MiB")
        connection.send(tail)
        response = connection.getresponse()
        body = response.read().decode("utf-8", "replace").strip()
        if response.status != 200 or not body.startswith("https://"):
            raise SystemExit(f"catbox said {response.status}: {body[:200]}")
        return body
    finally:
        connection.close()


def check_size(url: str, expected: int) -> None:
    # catbox answers HEAD with content-length 0; Content-Range is the real size.
    # Ask for two bytes so the zip signature can be checked from the same request.
    request = urllib.request.Request(url, headers={"User-Agent": "curl/8.4.0", "Range": "bytes=0-1"})
    with urllib.request.urlopen(request, timeout=120) as response:
        content_range = response.headers.get("content-range") or ""
        first = response.read(2)
    if first != b"PK":
        raise SystemExit(f"{url} does not serve a zip (started with {first!r})")
    if "/" not in content_range:
        raise SystemExit(f"{url} gave no Content-Range: {content_range!r}")
    total = int(content_range.rsplit("/", 1)[1])
    if total != expected:
        raise SystemExit(f"{url}: remote {total} bytes, local {expected}")
    log(f"  verified {url} ({total} bytes)")


def run_script(*args: str) -> None:
    result = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)
    log(result.stdout.rstrip())
    if result.returncode != 0:
        raise SystemExit(f"altsource.py {' '.join(args)} failed:\n{result.stderr}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Publish one release to both AltStore sources.")
    parser.add_argument("--version", required=True, help="tweak version, e.g. 2.5.0")
    parser.add_argument("--notes", default="", help="release notes text")
    parser.add_argument("--notes-file", default="", help="file with the release notes")
    parser.add_argument("--workdir", default="_build", help="where downloads and the upload cache live")
    parser.add_argument("--push", action="store_true", help="commit and push the updated sources")
    parser.add_argument(
        "--tg",
        action="store_true",
        help="also post each IPA to the Telegram channel (needs the TG_* environment)",
    )
    for variant in VARIANTS:
        parser.add_argument(f"--{variant}-ipa", default="", help=f"local {variant} IPA")
        parser.add_argument(f"--{variant}-url", default="", help=f"direct URL of the {variant} IPA")
    args = parser.parse_args(argv)

    notes = args.notes
    if args.notes_file:
        notes = pathlib.Path(args.notes_file).read_text(encoding="utf-8").strip()
    if not notes:
        parser.error("pass --notes or --notes-file")

    workdir = pathlib.Path(args.workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    notes_path = workdir / f"notes-{args.version}.txt"
    notes_path.write_text(notes + "\n", encoding="utf-8")

    cache_path = workdir / "catbox-uploads.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}

    for variant, (source, template) in VARIANTS.items():
        local = getattr(args, f"{variant}_ipa")
        remote = getattr(args, f"{variant}_url")
        if not local and not remote:
            log(f"== {variant}: skipped (no --{variant}-ipa / --{variant}-url)")
            continue

        log(f"== {variant}")
        ipa = pathlib.Path(local) if local else download(remote, workdir / f"{variant}-{args.version}.ipa")
        run_script("stamp", "--ipa", str(ipa), "--release-version", args.version)

        key = f"{variant}-{args.version}"
        url = cache.get(key)
        if url:
            log(f"  reusing upload {url}")
        else:
            url = upload(ipa)
            log(f"  uploaded to {url}")
            cache[key] = url
            cache_path.write_text(json.dumps(cache, indent=2, sort_keys=True), encoding="utf-8")
        check_size(url, ipa.stat().st_size)

        run_script(
            "update",
            "--source", str(source),
            "--template", str(template),
            "--ipa", str(ipa),
            "--marketing-version", args.version,
            "--notes-file", str(notes_path),
            "--download-url", url,
        )
        run_script("validate", str(source))

        if args.tg:
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "tg_upload.py"),
                    "--file", str(ipa),
                    "--version", args.version,
                    "--variant", variant,
                ],
                cwd=ROOT,
                env=os.environ,
                check=True,
            )

    if args.push:
        changes = subprocess.run(
            ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip()
        if not changes:
            log("nothing to commit - the sources already describe this release")
            return 0
        subprocess.run(["git", "add", "apps.json", "apps-patched.json"], cwd=ROOT, check=True)
        subprocess.run(
            ["git", "commit", "-m", f"Publish {args.version} to both sources"], cwd=ROOT, check=True
        )
        subprocess.run(
            ["git", "-c", "http.sslBackend=openssl", "push", "origin", "HEAD:main"],
            cwd=ROOT,
            check=True,
        )
        log("pushed")
    else:
        log("sources updated locally; re-run with --push to commit and push")
    return 0


if __name__ == "__main__":
    sys.exit(main())
