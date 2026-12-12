"""Read the profile header and career statistics, leaving bout history in the HTML."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup


BASE_URL = "https://www.ufcstats.com/"
ID_PATTERN = re.compile(r"[0-9a-fA-F]{16}")
RECORD = re.compile(r"Record:\s*(\d+)-(\d+)-(\d+)(?:\s*\((\d+)\s*NCs?\))?", re.I)
MISSING = {"", "-", "--", "---", "n/a"}


class ProfileParseError(ValueError):
    pass


@dataclass(frozen=True)
class FighterProfile:
    fighter_id: str
    fighter_name: str
    nickname: str | None
    wins: int
    losses: int
    draws: int
    no_contests: int | None
    height_inches: int | None
    weight_lbs: Decimal | None
    reach_inches: Decimal | None
    stance: str | None
    date_of_birth: date | None
    sig_str_landed_per_min: Decimal | None
    sig_str_accuracy_pct: Decimal | None
    sig_str_absorbed_per_min: Decimal | None
    sig_str_defense_pct: Decimal | None
    takedown_avg_per_15_min: Decimal | None
    takedown_accuracy_pct: Decimal | None
    takedown_defense_pct: Decimal | None
    submission_avg_per_15_min: Decimal | None
    parse_issues: tuple[str, ...]

    @property
    def parse_status(self) -> str:
        return "partial" if self.parse_issues else "complete"


def detail_id(url: str, kind: str) -> str | None:
    """Accept only UFCStats detail links of the requested kind."""
    try:
        parsed = urlparse(urljoin(BASE_URL, url.strip()))
    except ValueError:
        return None
    parts = parsed.path.strip("/").split("/")
    if (
        parsed.scheme in {"http", "https"}
        and parsed.hostname in {"ufcstats.com", "www.ufcstats.com"}
        and len(parts) == 2 and parts[0] == kind and ID_PATTERN.fullmatch(parts[1])
    ):
        return parts[1].lower()
    return None


def event_fighter_ids(html: str, fight_ids: set[str]) -> set[str]:
    soup = BeautifulSoup(html, "html.parser")
    ids = set()
    for row in soup.select("tr.row-clickable, tr.js-fight-details-click"):
        link = row.get("data-href") or row.get("data-link") or ""
        if detail_id(link, "fight-details") not in fight_ids:
            continue
        for anchor in row.select("a[href]"):
            fighter_id = detail_id(anchor["href"], "fighter-details")
            if fighter_id:
                ids.add(fighter_id)
    return ids


def _height(value: str) -> int:
    match = re.fullmatch(r"(\d+)'\s*(\d{1,2})\"", value)
    if not match or int(match[2]) >= 12 or int(match[1]) == 0:
        raise ValueError
    return 12 * int(match[1]) + int(match[2])


def _number(value: str, suffix: str = "") -> Decimal:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*" + re.escape(suffix), value)
    if not match:
        raise ValueError
    number = Decimal(match[1])
    if (suffix == "%" and number > 100) or (suffix in {'"', "lbs."} and not number):
        raise ValueError
    return number


def parse_fighter_profile(fighter_id: str, html: str) -> FighterProfile:
    soup = BeautifulSoup(html, "html.parser")
    name = soup.select_one(".b-content__title-highlight")
    record = soup.select_one(".b-content__title-record")
    nickname = soup.select_one(".b-content__Nickname")
    fighter_name = name.get_text(" ", strip=True) if name else ""
    match = RECORD.fullmatch(record.get_text(" ", strip=True)) if record else None
    if not fighter_name or not match:
        raise ProfileParseError("Missing fighter name or valid record")

    values = {}
    for item in soup.select("ul.b-list__box-list li"):
        label, separator, value = item.get_text(" ", strip=True).partition(":")
        if separator:
            values[re.sub(r"[\s.]", "", label).lower()] = value.strip()
    # A blank attribute is normal, but a missing section may be an unfinished page.
    if not {"height", "weight", "slpm", "stracc", "sapm", "strdef",
            "tdavg", "tdacc", "tddef", "subavg"} <= values.keys():
        raise ProfileParseError("Incomplete fighter attributes or career statistics")

    issues = []

    def field(key, convert=str):
        value = values.get(key, "")
        if value.lower() in MISSING:
            issues.append(f"{key}_missing")
            return None
        try:
            return convert(value)
        except ValueError:
            issues.append(f"{key}_invalid")
            return None

    alias = nickname.get_text(" ", strip=True).strip('"') if nickname else ""
    return FighterProfile(
        fighter_id=fighter_id,
        fighter_name=fighter_name,
        nickname=None if alias.lower() in MISSING else alias,
        wins=int(match[1]), losses=int(match[2]), draws=int(match[3]),
        no_contests=int(match[4]) if match[4] else None,
        height_inches=field("height", _height),
        weight_lbs=field("weight", lambda v: _number(v, "lbs.")),
        reach_inches=field("reach", lambda v: _number(v, '"')),
        stance=field("stance"),
        date_of_birth=field("dob", lambda v: datetime.strptime(v, "%b %d, %Y").date()),
        sig_str_landed_per_min=field("slpm", _number),
        sig_str_accuracy_pct=field("stracc", lambda v: _number(v, "%")),
        sig_str_absorbed_per_min=field("sapm", _number),
        sig_str_defense_pct=field("strdef", lambda v: _number(v, "%")),
        takedown_avg_per_15_min=field("tdavg", _number),
        takedown_accuracy_pct=field("tdacc", lambda v: _number(v, "%")),
        takedown_defense_pct=field("tddef", lambda v: _number(v, "%")),
        submission_avg_per_15_min=field("subavg", _number),
        parse_issues=tuple(issues),
    )
