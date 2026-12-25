import threading
import time
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest
from conftest import CUTOFF, FakeBluesky

from link_digest.bluesky import Account, BlueskyClient, BlueskyError

ALICE = Account("did:plc:alice", "alice.example.com")
ANA = Account("did:plc:ana", "ana.example.com")


def urls(shares):
    return [share.link.url for share in shares]


def item(when, url="https://example.org/a", **extra):
    record = {"embed": {"$type": "app.bsky.embed.external", "external": {"uri": url}}}
    uri = "at://did:plc:ana/app.bsky.feed.post/1"
    return {"post": {"uri": uri, "indexedAt": when, "record": record}, **extra}


def test_follows_are_fetched_across_multiple_pages(sample_bluesky):
    follows = sample_bluesky.client().get_follows("me.example.com")

    assert [f.handle for f in follows] == [
        "alice.example.com",
        "bob.example.com",
        "carol.example.com",
    ]
    assert sample_bluesky.requests == [("me.example.com", None), ("me.example.com", "follows-2")]


def test_feed_is_paged_until_window_ends_and_old_posts_excluded(sample_bluesky):
    shares = sample_bluesky.client().get_shares(ALICE, CUTOFF)

    # Page 2 offers a cursor for page 3, but it already reached old posts.
    assert sample_bluesky.requests == [("did:plc:alice", None), ("did:plc:alice", "alice-2")]
    assert "https://classic.example.net/essay" in urls(shares)  # from page 2
    assert "https://too-old.example.net/" not in urls(shares)


def test_new_repost_of_old_post_counts_for_the_reposter(sample_bluesky):
    shares = sample_bluesky.client().get_shares(ALICE, CUTOFF)

    repost = next(s for s in shares if s.link.url == "https://classic.example.net/essay")
    assert repost.sharer == ALICE  # not dave, who wrote it in 2023
    assert repost.when == datetime(2026, 12, 25, 20, 0, tzinfo=UTC)
    assert repost.post_url == "https://bsky.app/profile/did:plc:dave/post/old"


def test_old_pinned_post_is_skipped_and_does_not_stop_paging(sample_bluesky):
    # The pinned post from 2024 is the first item on page 1.
    shares = sample_bluesky.client().get_shares(ALICE, CUTOFF)

    assert "https://pinned.example.net/" not in urls(shares)
    assert ("did:plc:alice", "alice-2") in sample_bluesky.requests


def test_share_exactly_at_the_cutoff_counts():
    fake = FakeBluesky(
        {(ANA.did, None): {"feed": [item("2026-12-25T11:17:00Z"), item("2026-12-25T11:16:59Z")]}}
    )
    assert len(fake.client().get_shares(ANA, CUTOFF)) == 1


def test_malformed_feed_items_are_skipped():
    good = item("2026-12-26T10:00:00Z")
    bad = [
        None,
        "text",
        {},
        {"post": None},
        {"post": {"indexedAt": 5}},
        item("not a date"),
        item("2026-12-26T10:00:00Z", reason="odd"),
        {"post": {**good["post"], "uri": None}},
        {"post": {**good["post"], "record": []}},
    ]
    fake = FakeBluesky({(ANA.did, None): {"feed": [*bad, good]}})
    assert urls(fake.client().get_shares(ANA, CUTOFF)) == ["https://example.org/a"]


def test_repeating_cursor_is_an_error_not_an_endless_loop():
    page = {"feed": [], "cursor": "same"}
    fake = FakeBluesky({(ANA.did, None): page, (ANA.did, "same"): page})
    with pytest.raises(BlueskyError):
        fake.client().get_shares(ANA, CUTOFF)


def test_429_response_is_retried_and_obeys_retry_after():
    fake = FakeBluesky(
        {
            (ANA.did, None): [
                httpx.Response(429, headers={"Retry-After": "7"}),
                {"feed": [item("2026-12-26T10:00:00Z")]},
            ]
        }
    )
    assert len(fake.client().get_shares(ANA, CUTOFF)) == 1
    assert fake.sleeps == [7]


def test_retry_after_can_be_a_date():
    later = format_datetime(datetime.now(UTC) + timedelta(seconds=60))
    answers = [httpx.Response(503, headers={"Retry-After": later}), {"feed": []}]
    fake = FakeBluesky({(ANA.did, None): answers})
    fake.client().get_shares(ANA, CUTOFF)
    assert 50 < fake.sleeps[0] <= 60


def test_server_errors_are_retried_three_times_with_increasing_waits():
    fake = FakeBluesky({(ANA.did, None): httpx.Response(500)})
    with pytest.raises(BlueskyError, match="HTTP 500"):
        fake.client().get_shares(ANA, CUTOFF)
    assert len(fake.requests) == 4  # the first try and 3 retries
    assert fake.sleeps == [1, 2, 4]


def test_very_long_retry_after_gives_up_instead_of_asking_early():
    answer = httpx.Response(429, headers={"Retry-After": "3600"})
    fake = FakeBluesky({(ANA.did, None): answer})
    with pytest.raises(BlueskyError):
        fake.client().get_shares(ANA, CUTOFF)
    assert len(fake.requests) == 1
    assert fake.sleeps == []


def test_timeouts_are_retried_and_set_to_20_seconds():
    seen = []

    def answer(request):
        seen.append(request.extensions["timeout"])
        if len(seen) == 1:
            raise httpx.ReadTimeout("slow")
        return httpx.Response(200, json={"feed": []})

    client = BlueskyClient(httpx.MockTransport(answer), sleep=lambda _: None)
    assert client.get_shares(ANA, CUTOFF) == []
    assert len(seen) == 2
    assert set(seen[0].values()) == {20}


def test_at_most_five_requests_run_at_once():
    lock = threading.Lock()
    running = 0
    most = 0

    def answer(request):
        nonlocal running, most
        with lock:
            running += 1
            most = max(most, running)
        time.sleep(0.01)
        with lock:
            running -= 1
        return httpx.Response(200, json={"feed": []})

    client = BlueskyClient(httpx.MockTransport(answer))
    accounts = [Account(f"did:plc:{n}", f"{n}.example.com") for n in range(20)]
    assert client.get_all_shares(accounts, CUTOFF) == ([], 0)
    assert 1 < most <= 5
