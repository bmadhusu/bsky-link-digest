"""Write the digest as a subject line, plain text and HTML."""

from dataclasses import dataclass
from datetime import datetime
from html import escape

from .ranking import RankedLink

MAX_HANDLES = 5


@dataclass(frozen=True)
class Digest:
    subject: str
    text: str
    html: str


def render_digest(
    links: list[RankedLink], *, now: datetime, window_hours: int, failed_accounts: int
) -> Digest:
    # Not "%d", which would give "Jan 05" instead of "Jan 5".
    subject = f"Link digest: {now:%a %b} {now.day}"
    hours = _count(window_hours, "hour")
    if links:
        intro = f"Most shared by the people you follow in the last {hours}."
    else:
        intro = f"Nothing today: the people you follow shared no links in the last {hours}."
    footer = ""
    if failed_accounts:
        footer = f"{_count(failed_accounts, 'account')} could not be read."

    text_parts = [subject, intro]
    text_parts += [_text_item(number, link) for number, link in enumerate(links, 1)]
    if footer:
        text_parts.append(footer)

    items = "\n".join(_html_item(link) for link in links)
    html = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>{escape(subject)}</title></head>
<body style="font-family: sans-serif; max-width: 600px; margin: auto; padding: 16px;">
<h1 style="font-size: 20px;">{escape(subject)}</h1>
<p>{escape(intro)}</p>
{f"<ol>\n{items}\n</ol>" if links else ""}
{f"<p><small>{escape(footer)}</small></p>" if footer else ""}
</body>
</html>
"""
    return Digest(subject, "\n\n".join(text_parts) + "\n", html)


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def _shared_by(link: RankedLink) -> str:
    total = len(link.handles)
    people = "1 person" if total == 1 else f"{total} people"
    names = ", ".join(f"@{handle}" for handle in link.handles[:MAX_HANDLES])
    more = f" and {total - MAX_HANDLES} more" if total > MAX_HANDLES else ""
    return f"Shared by {people}: {names}{more}"


def _text_item(number: int, link: RankedLink) -> str:
    lines = [f"{number}. {link.title or link.url}", link.site, _shared_by(link)]
    if link.title:
        lines.insert(1, link.url)
    lines.append(f"Bluesky post: {link.post_url}")
    return "\n   ".join(lines)


def _html_item(link: RankedLink) -> str:
    # escape() also escapes quotes, so it is safe inside href="..." too.
    return f"""<li style="margin-bottom: 16px;">
<a href="{escape(link.url)}"><strong>{escape(link.title or link.url)}</strong></a><br>
{escape(link.site)}<br>
<small>{escape(_shared_by(link))} &middot; <a href="{escape(link.post_url)}">See post</a></small>
</li>"""
