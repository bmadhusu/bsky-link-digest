"""Read follows and posts from Bluesky's public, read-only API."""

import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from .links import Link, clean_text, dig, find_links

BASE_URL = "https://public.api.bsky.app/xrpc/"
MAX_AT_ONCE = 5
TIMEOUT_SECONDS = 20
MAX_RETRIES = 3
# If the server asks for a longer wait than this, give up rather than either
# hanging the daily job or ignoring the server's request.
LONGEST_WAIT_SECONDS = 120


class BlueskyError(Exception):
    """Bluesky could not be read."""


@dataclass(frozen=True)
class Account:
    did: str  # permanent ID; a handle can change
    handle: str


@dataclass(frozen=True)
class Share:
    link: Link
    sharer: Account
    when: datetime
    post_url: str


def parse_time(value: Any) -> datetime | None:
    try:
        when = datetime.fromisoformat(value)
        return when.replace(tzinfo=UTC) if when.tzinfo is None else when.astimezone(UTC)
    except (TypeError, ValueError, OverflowError):
        return None


def post_web_url(at_uri: Any) -> str | None:
    """Turn at://<did>/app.bsky.feed.post/<id> into a bsky.app address."""
    if not isinstance(at_uri, str):
        return None
    match at_uri.removeprefix("at://").split("/"):
        case [did, "app.bsky.feed.post", post_id] if did and post_id:
            return clean_text(f"https://bsky.app/profile/{did}/post/{post_id}")
    return None


class BlueskyClient:
    def __init__(
        self,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        """Tests pass a fake `transport` and `sleep`; real runs use the defaults."""
        self._http = httpx.Client(
            base_url=BASE_URL,
            timeout=TIMEOUT_SECONDS,
            transport=transport,
            headers={"User-Agent": "link-digest/1.0"},
        )
        self._sleep = sleep

    def __enter__(self) -> "BlueskyClient":
        return self

    def __exit__(self, *_: object) -> None:
        self._http.close()

    def get_follows(self, handle: str) -> list[Account]:
        accounts: dict[str, Account] = {}
        for follow in self._get_pages("app.bsky.graph.getFollows", handle, "follows"):
            did = dig(follow, "did")
            if isinstance(did, str) and did:
                handle_text = clean_text(dig(follow, "handle")) or clean_text(did)
                accounts[did] = Account(did, handle_text)
        return list(accounts.values())

    def get_shares(self, account: Account, cutoff: datetime) -> list[Share]:
        """Return every link this account shared at or after `cutoff`."""
        shares = []
        reached_old_posts = False

        def stop() -> bool:
            return reached_old_posts

        for item in self._get_pages("app.bsky.feed.getAuthorFeed", account.did, "feed", stop):
            when = _share_time(item)
            if when is None:
                continue
            if when < cutoff:
                # Finish this page, but do not ask for another one.
                reached_old_posts = True
                continue
            post = dig(item, "post")
            post_url = post_web_url(dig(post, "uri"))
            if post_url:
                shares += [Share(link, account, when, post_url) for link in find_links(post)]
        return shares

    def get_all_shares(
        self, accounts: list[Account], cutoff: datetime
    ) -> tuple[list[Share], int]:
        """Return the shares from all accounts, and how many accounts failed."""

        def fetch(account: Account) -> list[Share] | None:
            try:
                return self.get_shares(account, cutoff)
            except BlueskyError:
                return None

        with ThreadPoolExecutor(max_workers=MAX_AT_ONCE) as pool:
            results = list(pool.map(fetch, accounts))
        shares = [share for result in results if result is not None for share in result]
        return shares, results.count(None)

    def _get_pages(
        self,
        endpoint: str,
        actor: str,
        list_name: str,
        stop: Callable[[], bool] = lambda: False,
    ) -> Iterator[Any]:
        """Yield items page by page, until there is no cursor or stop() is true."""
        params = {"actor": actor, "limit": "100"}
        seen_cursors = set()
        while True:
            data = self._get(endpoint, params)
            items = dig(data, list_name)
            if not isinstance(items, list):
                raise BlueskyError("Bluesky sent an unexpected response")
            yield from items
            cursor = dig(data, "cursor")
            if not cursor or stop():
                return
            if not isinstance(cursor, str) or cursor in seen_cursors:
                raise BlueskyError("Bluesky sent a broken page cursor")
            seen_cursors.add(cursor)
            params["cursor"] = cursor

    def _get(self, endpoint: str, params: dict[str, str]) -> Any:
        for attempt in range(MAX_RETRIES + 1):
            wait = 2.0**attempt  # 1, 2, then 4 seconds
            try:
                response = self._http.get(endpoint, params=params)
            except httpx.HTTPError as error:
                problem = type(error).__name__
            else:
                if response.is_success:
                    try:
                        return response.json()
                    except ValueError:
                        raise BlueskyError("Bluesky sent a reply that is not JSON") from None
                problem = f"HTTP {response.status_code}"
                if response.status_code != 429 and response.status_code < 500:
                    raise BlueskyError(problem)  # e.g. 400: asking again won't help
                asked = _retry_after(response)
                wait = wait if asked is None else asked
            if attempt == MAX_RETRIES or wait > LONGEST_WAIT_SECONDS:
                break
            self._sleep(wait)
        raise BlueskyError(problem)


def _share_time(item: Any) -> datetime | None:
    """When this feed item was shared, or None if the item should be skipped."""
    if not isinstance(item, dict):
        return None
    reason = item.get("reason")
    if reason is None:
        return parse_time(dig(item, "post", "indexedAt"))
    if dig(reason, "$type") == "app.bsky.feed.defs#reasonRepost":
        return parse_time(dig(reason, "indexedAt"))
    return None  # pinned post, or a kind of item we don't know


def _retry_after(response: httpx.Response) -> float | None:
    """Seconds to wait. The header may hold a number of seconds or a date."""
    value = response.headers.get("Retry-After", "").strip()
    if value.isdecimal():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - datetime.now(UTC)).total_seconds())
