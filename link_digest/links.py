"""Find the links in a Bluesky post, and clean them up so duplicates merge."""

from dataclasses import dataclass
from typing import Any
from urllib.parse import SplitResult, unquote_plus, urlsplit, urlunsplit

TRACKING_PARAMS = {"fbclid", "gclid", "mc_cid", "mc_eid"}
IGNORED_SITES = {"bsky.app"}
DEFAULT_PORTS = {"http": ":80", "https": ":443"}


@dataclass(frozen=True)
class Link:
    key: str  # cleaned-up address, used only to decide "is this the same page?"
    url: str  # address to put in the email
    site: str
    title: str = ""


def dig(value: Any, *keys: str) -> Any:
    """Follow keys through nested dicts; return None if any step is missing."""
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def dig_list(value: Any, *keys: str) -> list:
    found = dig(value, *keys)
    return found if isinstance(found, list) else []


def clean_text(value: Any) -> str:
    """Make text from a post safe to handle: one line, always encodable."""
    if not isinstance(value, str):
        return ""
    # Half of an emoji pair ("lone surrogate") would crash the email encoder.
    value = value.encode("utf-8", "replace").decode("utf-8")
    return " ".join("".join(c if c.isprintable() else " " for c in value).split())


def make_link(raw_url: Any, title: Any = "") -> Link | None:
    """Build a Link, or return None if this address should be ignored."""
    if not isinstance(raw_url, str):
        return None
    raw_url = raw_url.strip()
    if any(c.isspace() or not c.isprintable() for c in raw_url):
        return None
    try:
        parts = urlsplit(raw_url)
        host = parts.hostname
        _ = parts.port  # reading this raises ValueError for a bad port
    except ValueError:
        return None
    if parts.scheme not in DEFAULT_PORTS or not host:
        return None

    site = host.removeprefix("www.")
    if site in IGNORED_SITES:
        return None

    query = "&".join(p for p in parts.query.split("&") if p and not _is_tracking(p))
    netloc = parts.netloc.lower().removesuffix(DEFAULT_PORTS[parts.scheme])
    key = SplitResult("https", netloc.removeprefix("www."), parts.path.rstrip("/"), query, "")
    return Link(
        key=urlunsplit(key),
        url=urlunsplit(parts._replace(query=query)),
        site=site,
        title=clean_text(title),
    )


def _is_tracking(param: str) -> bool:
    name = unquote_plus(param.split("=", 1)[0]).lower()
    return name.startswith("utm_") or name in TRACKING_PARAMS


def find_links(post: Any) -> list[Link]:
    """Return each different link in a post, including in a post it quotes."""
    found = _links_in_record(dig(post, "record")) + _links_in_record(_quoted_record(post))
    unique: dict[str, Link] = {}
    for link in found:
        # The text and the card often hold the same link; only cards have titles.
        if link.key not in unique or (link.title and not unique[link.key].title):
            unique[link.key] = link
    return list(unique.values())


def _links_in_record(record: Any) -> list[Link]:
    links = []

    embed = dig(record, "embed")
    if dig(embed, "$type") == "app.bsky.embed.recordWithMedia":
        embed = dig(embed, "media")
    if dig(embed, "$type") == "app.bsky.embed.external":
        links.append(make_link(dig(embed, "external", "uri"), dig(embed, "external", "title")))

    for facet in dig_list(record, "facets"):
        for feature in dig_list(facet, "features"):
            if dig(feature, "$type") == "app.bsky.richtext.facet#link":
                links.append(make_link(dig(feature, "uri")))

    return [link for link in links if link]


def _quoted_record(post: Any) -> Any:
    """Return the record of the quoted post, if there is one.

    `post.record.embed` only holds the quoted post's ID. The server puts its
    contents in `post.embed` (the "view").
    """
    embed = dig(post, "embed")
    kind = dig(embed, "$type")
    if kind == "app.bsky.embed.record#view":
        return dig(embed, "record", "value")
    if kind == "app.bsky.embed.recordWithMedia#view":
        return dig(embed, "record", "record", "value")
    return None
