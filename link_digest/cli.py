"""The command line: fetch, rank, then send (or write files for a dry run).

Everything printed here can end up in public GitHub Actions logs, so print only
counts and setting names: no addresses, handles, links or passwords.
"""

import argparse
import os
import sys
import time
import traceback
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from .bluesky import BlueskyClient, BlueskyError
from .mailer import MailError, send_digest
from .ranking import rank_links
from .render import Digest, render_digest
from .settings import Settings, SettingsError, load_settings


class TooManyFailures(Exception):
    """So many accounts failed that the digest would be misleading."""


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    now: datetime | None = None,
    transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Run the program and return its exit code. Tests replace the keyword arguments."""
    parser = argparse.ArgumentParser(
        prog="python -m link_digest",
        description="Email the links most shared by the people you follow on Bluesky.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="write digest.html and digest.txt instead of sending an email",
    )
    args = parser.parse_args(argv)

    try:
        settings = load_settings(os.environ if env is None else env, dry_run=args.dry_run)
        with BlueskyClient(transport, sleep) as client:
            digest = build_digest(client, settings, now or datetime.now(UTC))
        if settings.mail is None:
            Path("digest.html").write_text(digest.html, encoding="utf-8")
            Path("digest.txt").write_text(digest.text, encoding="utf-8")
            print("Dry run: wrote digest.html and digest.txt. No email was sent.")
        else:
            send_digest(digest, settings.mail)
            print("Email sent.")
    except (SettingsError, BlueskyError, TooManyFailures, MailError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        # A bug. Show where it happened, but not the message, which could
        # contain private values.
        print(f"Unexpected error: {type(error).__name__}", file=sys.stderr)
        for frame in traceback.extract_tb(error.__traceback__):
            print(f"  {frame.filename}:{frame.lineno} in {frame.name}", file=sys.stderr)
        return 1
    return 0


def build_digest(client: BlueskyClient, settings: Settings, now: datetime) -> Digest:
    try:
        follows = client.get_follows(settings.handle)
    except BlueskyError as error:
        hint = "; check BSKY_HANDLE" if str(error) == "HTTP 400" else ""
        raise BlueskyError(f"Could not fetch the follow list ({error}{hint})") from None

    cutoff = now - timedelta(hours=settings.window_hours)
    shares, failed = client.get_all_shares(follows, cutoff)
    print(f"Read {len(follows) - failed} of {len(follows)} accounts.")
    if failed * 2 > len(follows):
        raise TooManyFailures(f"{failed} of {len(follows)} accounts could not be read")

    return render_digest(
        rank_links(shares, settings.top_n),
        now=now,
        window_hours=settings.window_hours,
        failed_accounts=failed,
    )
