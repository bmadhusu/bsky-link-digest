from datetime import UTC, datetime

from conftest import NOW

from link_digest.links import clean_text
from link_digest.ranking import RankedLink
from link_digest.render import render_digest


def render(links, failed=0, now=NOW):
    return render_digest(links, now=now, window_hours=24, failed_accounts=failed)


def link(title="A title", handles=("ana.example.com",), url="https://example.org/a"):
    return RankedLink(url, title, "example.org", list(handles), "https://bsky.app/profile/x/post/1")


def test_html_in_title_is_escaped():
    digest = render(
        [link('<script>alert("hi")</script>', ["<i>ana"], 'https://example.org/"><img>')]
    )
    assert "<script>" not in digest.html
    assert "&lt;script&gt;alert(&quot;hi&quot;)&lt;/script&gt;" in digest.html
    assert "<i>" not in digest.html
    assert "<img>" not in digest.html


def test_each_link_shows_all_its_details_in_both_versions():
    digest = render([link()])
    for body in (digest.html, digest.text):
        assert "A title" in body
        assert "https://example.org/a" in body
        assert "Shared by 1 person: @ana.example.com" in body
        assert "https://bsky.app/profile/x/post/1" in body
    assert "\n   example.org\n" in digest.text
    assert "\nexample.org<br>" in digest.html


def test_link_without_title_shows_its_url():
    digest = render([link(title="")])
    assert "<strong>https://example.org/a</strong>" in digest.html
    assert "1. https://example.org/a" in digest.text


def test_at_most_five_handles_are_listed():
    digest = render([link(handles=[f"p{n}" for n in range(7)])])
    assert "Shared by 7 people: @p0, @p1, @p2, @p3, @p4 and 2 more" in digest.text
    assert "@p5" not in digest.html


def test_subject_has_day_and_date():
    assert render([]).subject == "Link digest: Sat Dec 26"
    assert render([], now=datetime(2027, 1, 5, tzinfo=UTC)).subject == "Link digest: Tue Jan 5"


def test_footer_counts_unread_accounts():
    assert "1 account could not be read." in render([link()], failed=1).text
    assert "2 accounts could not be read." in render([], failed=2).html
    assert "could not be read" not in render([link()]).text


def test_text_from_posts_is_made_safe_to_send():
    assert clean_text("two\nlines\x00 \ud800") == "two lines ?"
