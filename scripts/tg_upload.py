#!/usr/bin/env python3
r"""Post a build to the Telegram channel over MTProto.

The HTTP Bot API is not enough for this: it refuses uploads above 50 MB, and its
"fetch this URL" mode is refused for almost every host (telegram.org works,
catbox and GitHub do not), so a 150 MB IPA can only arrive over MTProto. A
client logged in with the bot token can upload up to 2 GB in one go - which is
how this channel's predecessor published its builds (it shipped a .NET
WTelegramClient binary doing exactly this).

The caption is generated from the IPA, not typed: version, base app, the
sha256 the source file records, and the project link. Release notes stay in
GitHub - the channel only carries the file and what is needed to verify it.

    python3 scripts/tg_upload.py --file x.ipa --variant plain --version 2.5.0

Environment: TG_API_ID, TG_API_HASH, TG_BOT_TOKEN, TG_CHAT_ID (default @zbzxbg),
TG_SESSION (optional StringSession), TG_PROXY (optional, e.g. socks5://127.0.0.1:7897).
"""

from __future__ import annotations

import argparse
import asyncio
import os
import pathlib
import sys

try:
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    from telethon.tl.types import DocumentAttributeFilename
except ImportError:  # pragma: no cover
    raise SystemExit("pip install telethon")

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from altsource import inspect_ipa  # noqa: E402

REPO_URL = "https://github.com/zbzxbg/EeveeSpotifyEvolved"
# Jailbroken users read the channel too; their package is the .deb pair in the
# same release. `/releases/latest` rather than `/releases` so nobody lands on an
# older version and downloads the wrong one.
DEB_URL = "https://github.com/zbzxbg/EeveeSpotifyEvolved/releases/latest"

VARIANTS = ("plain", "patched")


def env(name: str, default: str = "") -> str:
    value = os.environ.get(name, "").strip()
    if not value and not default:
        raise SystemExit(f"set {name}")
    return value or default


def caption_for(path: pathlib.Path, version: str, variant: str) -> str:
    """HTML caption: bold version line, the sha256 quoted *and* italic, the
    project link quoted. Telegram renders ``<blockquote>`` and ``<i>`` natively,
    and its web preview keeps the plain-text fallback readable."""
    info = inspect_ipa(path)
    title = f"v{version}-plain" if variant == "plain" else f"v{version}-patched(zxPluginsInject)"
    ios = info.minimum_os or "17.4"
    return "\n".join(
        [
            f"<b>{title}</b>",
            f"Support Spotify {info.short_version} · iOS {ios}+",
            "sha256:",
            f"<blockquote><i>{info.sha256}</i></blockquote>",
            "Made For:",
            f"<blockquote>{REPO_URL}</blockquote>",
            "rootless / roothide deb:",
            f"<blockquote>{DEB_URL}</blockquote>",
        ]
    )


async def main(args: argparse.Namespace) -> int:
    path = pathlib.Path(args.file)
    chat = args.chat or env("TG_CHAT_ID", "@zbzxbg")
    session = os.environ.get("TG_SESSION", "").strip()

    client = TelegramClient(StringSession(session), int(env("TG_API_ID")), env("TG_API_HASH"))
    proxy = os.environ.get("TG_PROXY", "").strip()
    if proxy:
        scheme, _, rest = proxy.partition("://")
        host, _, port = rest.partition(":")
        client.set_proxy((scheme or "socks5", host, int(port or "1080")))

    await client.start(bot_token=env("TG_BOT_TOKEN"))
    try:
        me = await client.get_me()
        caption = args.caption or caption_for(path, args.version, args.variant)
        filename = args.filename or f"EeveeSpotify-{args.version}-{args.variant}.ipa"
        print(f"logged in as @{me.username}; uploading {path.name} ({path.stat().st_size} B) as {filename}", flush=True)
        message = await client.send_file(
            chat,
            str(path),
            caption=caption,
            parse_mode=None if args.raw_caption else "html",
            force_document=True,
            part_size_kb=512,
            attributes=[DocumentAttributeFilename(filename)],
        )
        print(f"posted message {message.id}", flush=True)
        print("--- caption ---", flush=True)
        print(caption, flush=True)
    finally:
        await client.disconnect()
    return 0


def parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Post a build to the Telegram channel.")
    parser.add_argument("--file", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--variant", required=True, choices=VARIANTS)
    parser.add_argument("--chat", default="")
    parser.add_argument("--filename", default="")
    parser.add_argument("--caption", default="", help="override the generated caption (HTML)")
    parser.add_argument(
        "--raw-caption",
        action="store_true",
        help="send --caption as plain text instead of parsing it as HTML",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    sys.exit(asyncio.run(main(parse(sys.argv[1:]))))
