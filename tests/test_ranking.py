from datetime import timedelta

from conftest import NOW

from link_digest.bluesky import Account, Share
from link_digest.links import make_link
from link_digest.ranking import rank_links


def share(url, person, minutes_ago=10, title=""):
    account = Account(f"did:plc:{person}", f"{person}.example.com")
    when = NOW - timedelta(minutes=minutes_ago)
    return Share(make_link(url, title), account, when, f"https://bsky.app/{person}/{minutes_ago}")


def test_one_person_sharing_a_link_many_times_counts_once():
    shares = [share("https://a.org", "ana", minutes) for minutes in range(5)]
    shares += [share("https://b.org", "ana", 50), share("https://b.org", "ben", 60)]

    first, second = rank_links(shares, 10)
    assert (first.site, len(first.handles)) == ("b.org", 2)
    assert (second.site, len(second.handles)) == ("a.org", 1)


def test_ranking_uses_sharers_then_recency_then_url():
    shares = [
        # Tied on people and time, so alphabetical. Given in the "wrong" order.
        share("https://tie-b.org", "ana", 30),
        share("https://tie-a.org", "ben", 30),
        # One person, but more recent than the ties.
        share("https://recent.org", "ana", 5),
        # Two people, so first even though it is the oldest.
        share("https://popular.org", "ana", 500),
        share("https://popular.org", "ben", 600),
    ]
    expected = ["popular.org", "recent.org", "tie-a.org", "tie-b.org"]
    assert [link.site for link in rank_links(shares, 10)] == expected
    assert [link.site for link in rank_links(reversed(shares), 10)] == expected


def test_only_top_n_are_kept():
    shares = [share(f"https://site{n}.org", "ana", n) for n in range(12)]
    assert len(rank_links(shares, 10)) == 10
    assert len(rank_links(shares[:3], 10)) == 3


def test_merged_link_uses_https_and_newest_title_and_post():
    [link] = rank_links(
        [
            share("https://www.a.org/x", "ana", 30, "Older title"),
            share("http://a.org/x", "ben", 20, "Newer title"),
            share("http://a.org/x/", "cat", 10),
        ],
        10,
    )
    assert link.url == "https://www.a.org/x"
    assert link.title == "Newer title"
    assert link.handles == ["cat.example.com", "ben.example.com", "ana.example.com"]
    assert link.post_url == "https://bsky.app/cat/10"
