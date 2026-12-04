"""Parse and validate the completed-events index as one atomic batch."""

from dataclasses import dataclass
from datetime import date, datetime
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup


EVENT_ID_PATTERN = re.compile(r"^[0-9a-fA-F]+$")


class EventParseError(ValueError):
    pass


@dataclass(frozen=True)
class Event:
    event_id: str
    detail_url: str
    event_name: str
    event_date: date
    location: str


def parse_events(html: str) -> list[Event]:
    soup = BeautifulSoup(html, "html.parser")
    links = soup.select("tr a[href*='/event-details/']")
    if not links:
        raise EventParseError("No event links found; page may be incomplete or blocked")

    events: list[Event] = []
    seen: set[str] = set()
    for link in links:
        row = link.find_parent("tr")
        if row is None:
            raise EventParseError("Event link has no table row")

        detail_url = str(link.get("href", "")).strip()
        parsed_url = urlparse(detail_url)
        event_id = parsed_url.path.rstrip("/").rsplit("/", 1)[-1]
        if (
            parsed_url.scheme not in {"http", "https"}
            or parsed_url.hostname not in {"ufcstats.com", "www.ufcstats.com"}
            or not parsed_url.path.startswith("/event-details/")
            or not EVENT_ID_PATTERN.fullmatch(event_id)
        ):
            raise EventParseError(f"Invalid event detail URL: {detail_url!r}")
        if event_id in seen:
            raise EventParseError(f"Duplicate event ID in source page: {event_id}")
        seen.add(event_id)

        name = link.get_text(" ", strip=True)
        date_node = row.select_one("span.b-statistics__date")
        location_node = row.select_one("td.b-statistics__table-col_style_big-top-padding")
        if not name or date_node is None or location_node is None:
            raise EventParseError(f"Missing event fields for {event_id}")

        date_text = date_node.get_text(" ", strip=True)
        location = location_node.get_text(" ", strip=True)
        if not location:
            raise EventParseError(f"Missing location for {event_id}")
        try:
            event_date = datetime.strptime(date_text, "%B %d, %Y").date()
        except ValueError as exc:
            raise EventParseError(f"Invalid date for {event_id}: {date_text!r}") from exc

        events.append(Event(event_id, detail_url, name, event_date, location))

    return events
