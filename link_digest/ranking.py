"""Turn a pile of shares into a top-N list."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from .bluesky import Share


@dataclass(frozen=True)
class RankedLink:
    url: str
    title: str  # "" if no share had one
    site: str
    handles: list[str]  # every different sharer, most recent first
    post_url: str


def rank_links(shares: Iterable[Share], top_n: int) -> list[RankedLink]:
    groups: dict[str, list[Share]] = defaultdict(list)
    for share in shares:
        groups[share.link.key].append(share)

    # Newest first. The other fields only make the order repeatable.
    for group in groups.values():
        group.sort(key=lambda s: (-s.when.timestamp(), s.sharer.did, s.post_url, s.link.url))

    def sort_key(key: str) -> tuple[int, float, str]:
        group = groups[key]
        people = {share.sharer.did for share in group}
        return (-len(people), -group[0].when.timestamp(), key)

    return [_summarize(groups[key]) for key in sorted(groups, key=sort_key)[:top_n]]


def _summarize(group: list[Share]) -> RankedLink:
    """Combine all shares of one link. `group` is sorted newest first."""
    handles = {share.sharer.did: share.sharer.handle for share in group}
    urls = [share.link.url for share in group]
    return RankedLink(
        url=next((url for url in urls if url.startswith("https:")), urls[0]),
        title=next((share.link.title for share in group if share.link.title), ""),
        site=group[0].link.site,
        handles=list(handles.values()),
        post_url=group[0].post_url,
    )
