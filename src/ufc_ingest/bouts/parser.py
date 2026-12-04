"""Extract source bout IDs from one UFCStats event detail page."""

from dataclasses import dataclass
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup


FIGHT_ID_PATTERN = re.compile(r"^[0-9a-fA-F]+$")


class BoutParseError(ValueError):
    pass


@dataclass(frozen=True)
class BoutLink:
    fight_id: str
    detail_url: str
    bout_order: int


def parse_bout_links(html: str) -> list[BoutLink]:
    soup = BeautifulSoup(html, "html.parser")
    rows = soup.select("tr.row-clickable, tr.js-fight-details-click")
    if not rows:
        raise BoutParseError("No bout rows found; event page may be incomplete or blocked")

    bouts: list[BoutLink] = []
    seen: set[str] = set()
    for order, row in enumerate(rows, start=1):
        raw_url = str(row.get("data-href") or row.get("data-link") or "").strip()
        detail_url = urljoin("https://ufcstats.com/", raw_url)
        parsed_url = urlparse(detail_url)
        path_parts = parsed_url.path.strip("/").split("/")
        fight_id = path_parts[-1]
        if (
            parsed_url.scheme not in {"http", "https"}
            or parsed_url.hostname not in {"ufcstats.com", "www.ufcstats.com"}
            or len(path_parts) != 2
            or path_parts[0] != "fight-details"
            or not FIGHT_ID_PATTERN.fullmatch(fight_id)
        ):
            raise BoutParseError(f"Invalid bout URL in row {order}: {detail_url!r}")
        if fight_id in seen:
            raise BoutParseError(f"Duplicate bout ID in event page: {fight_id}")
        seen.add(fight_id)
        bouts.append(BoutLink(fight_id, detail_url, order))

    return bouts
