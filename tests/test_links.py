import pytest

from link_digest.links import find_links, make_link

CARD = {
    "$type": "app.bsky.embed.external",
    "external": {"uri": "https://example.org/card", "title": "Card title"},
}


def facet(uri):
    return {"features": [{"$type": "app.bsky.richtext.facet#link", "uri": uri}]}


def found(post):
    return [link.url for link in find_links(post)]


def test_link_found_in_link_card():
    [link] = find_links({"record": {"embed": CARD}})
    assert (link.url, link.title, link.site) == (
        "https://example.org/card",
        "Card title",
        "example.org",
    )


def test_link_found_in_text():
    post = {"record": {"facets": [facet("https://example.org/a"), facet("https://example.org/b")]}}
    assert found(post) == ["https://example.org/a", "https://example.org/b"]


def test_link_found_in_card_inside_quote_with_media():
    embed = {"$type": "app.bsky.embed.recordWithMedia", "media": CARD}
    assert found({"record": {"embed": embed}}) == ["https://example.org/card"]


@pytest.mark.parametrize(
    "view",
    [
        {"$type": "app.bsky.embed.record#view", "record": {"value": {"embed": CARD}}},
        {
            "$type": "app.bsky.embed.recordWithMedia#view",
            "record": {"record": {"value": {"facets": [facet("https://example.org/card")]}}},
        },
    ],
    ids=["quote", "quote-with-media"],
)
def test_link_found_in_quoted_post(view):
    assert found({"record": {"text": "look"}, "embed": view}) == ["https://example.org/card"]


def test_same_link_twice_in_one_post_counts_once_and_keeps_title():
    [link] = find_links(
        {"record": {"embed": CARD, "facets": [facet("http://www.example.org/card/")]}}
    )
    assert link.title == "Card title"


@pytest.mark.parametrize(
    "post",
    [
        None,
        [],
        {"record": None},
        {"record": {"embed": "text", "facets": "text"}},
        {"record": {"embed": {"$type": "app.bsky.embed.brandNew", "external": 1}}},
        {"record": {"embed": {"$type": "app.bsky.embed.external", "external": {"uri": 7}}}},
        {"record": {"facets": [None, {"features": [None, {"$type": "x"}]}]}},
        {"embed": {"$type": "app.bsky.embed.record#view", "record": {"notFound": True}}},
    ],
)
def test_malformed_posts_and_unknown_embeds_do_not_crash(post):
    assert find_links(post) == []


@pytest.mark.parametrize(
    "variant",
    [
        "https://example.org/page?id=1&utm_source=x&UTM_Medium=y",
        "https://example.org/page?fbclid=1&id=1&gclid=2&mc_cid=3&mc_eid=4",
        "https://www.example.org/page?id=1",
        "http://example.org/page?id=1",
        "https://example.org/page/?id=1",
        "https://EXAMPLE.org/page?id=1#section",
        "http://example.org:80/page?id=1",
    ],
)
def test_links_differing_only_by_tracking_www_scheme_or_slash_are_merged(variant):
    assert make_link(variant).key == make_link("https://example.org/page?id=1").key


def test_youtube_links_with_different_v_are_not_merged():
    first = make_link("https://www.youtube.com/watch?v=abc&utm_source=x")
    second = make_link("https://www.youtube.com/watch?v=xyz&utm_source=x")
    assert first.key != second.key
    assert first.url == "https://www.youtube.com/watch?v=abc"


def test_path_case_and_other_parameters_are_kept():
    assert make_link("https://a.org/P?b=%20&a=").url == "https://a.org/P?b=%20&a="
    assert make_link("https://a.org/P").key != make_link("https://a.org/p").key


@pytest.mark.parametrize(
    "url",
    [
        "https://bsky.app/profile/x",
        "https://www.bsky.app/",
        "javascript:alert(1)",
        "mailto:a@example.org",
        "ftp://example.org/file",
        "example.org",
        "https://",
        "https://[broken",
        "https://example.org:port/",
        "https://example.org/a b",
        "https://example.org/\ud800",
        "",
        None,
    ],
)
def test_unwanted_and_broken_links_are_ignored(url):
    assert make_link(url) is None
