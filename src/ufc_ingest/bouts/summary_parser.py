"""Parse event-page fight summaries into one record per bout."""

from dataclasses import dataclass
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from ufc_ingest.bouts.parser import FIGHT_ID_PATTERN, parse_bout_links


BASE_URL = "https://ufcstats.com/"
FINISH_TIME_PATTERN = re.compile(r"^(\d+):([0-5]\d)$")
STAT_NAMES = ("kd", "str", "td", "sub")


@dataclass(frozen=True)
class BoutSummary:
    fight_id: str
    fighter_1_id: str | None = None
    fighter_1_name: str | None = None
    fighter_2_id: str | None = None
    fighter_2_name: str | None = None
    outcome: str | None = None
    winner_fighter_id: str | None = None
    weight_class: str | None = None
    method: str | None = None
    method_detail: str | None = None
    finish_round: int | None = None
    finish_time_seconds: int | None = None
    is_title_fight: bool | None = None
    fighter_1_kd: int | None = None
    fighter_2_kd: int | None = None
    fighter_1_str: int | None = None
    fighter_2_str: int | None = None
    fighter_1_td: int | None = None
    fighter_2_td: int | None = None
    fighter_1_sub: int | None = None
    fighter_2_sub: int | None = None
    parse_issues: tuple[str, ...] = ()

    @property
    def parse_status(self) -> str:
        return "partial" if self.parse_issues else "complete"


def missing_source_row(fight_id: str) -> BoutSummary:
    return BoutSummary(fight_id=fight_id, parse_issues=("missing_source_row",))


def _fighter_identity(link, position: int, issues: list[str]) -> tuple[str | None, str | None]:
    name = link.get_text(" ", strip=True) or None
    if name is None:
        issues.append(f"fighter_{position}_name_missing")
    url = urlparse(urljoin(BASE_URL, str(link.get("href", ""))))
    parts = url.path.strip("/").split("/")
    if (
        url.scheme not in {"http", "https"}
        or url.hostname not in {"ufcstats.com", "www.ufcstats.com"}
        or len(parts) != 2
        or parts[0] != "fighter-details"
        or not FIGHT_ID_PATTERN.fullmatch(parts[1])
    ):
        issues.append(f"fighter_{position}_id_invalid")
        return None, name
    return parts[1], name


def _stat_pair(cell, name: str, issues: list[str]) -> tuple[int | None, int | None]:
    values = [p.get_text(" ", strip=True) for p in cell.select("p")]
    if len(values) != 2:
        issues.append(f"{name}_pair_missing")
        return None, None
    parsed: list[int | None] = []
    for position, value in enumerate(values, start=1):
        if value == "--":
            parsed.append(None)
        elif value.isdecimal():
            parsed.append(int(value))
        else:
            issues.append(f"fighter_{position}_{name}_invalid")
            parsed.append(None)
    return parsed[0], parsed[1]


def _parse_row(fight_id: str, row) -> BoutSummary:
    issues: list[str] = []
    cells = row.select("td")
    if len(cells) != 10:
        issues.append(f"expected_10_cells_got_{len(cells)}")

    fighter_links = row.select('a[href*="/fighter-details/"]')
    fighter_1_id = fighter_1_name = fighter_2_id = fighter_2_name = None
    if len(fighter_links) != 2:
        issues.append(f"expected_2_fighter_links_got_{len(fighter_links)}")
    else:
        fighter_1_id, fighter_1_name = _fighter_identity(fighter_links[0], 1, issues)
        fighter_2_id, fighter_2_name = _fighter_identity(fighter_links[1], 2, issues)
        if fighter_1_id is not None and fighter_1_id == fighter_2_id:
            issues.append("duplicate_fighter_id")

    values: dict[str, object] = {}
    if len(cells) == 10:
        result_label = " ".join(cells[0].get_text(" ", strip=True).upper().split())
        outcome = {"WIN": "win", "DRAW DRAW": "draw", "NC NC": "no_contest"}.get(result_label)
        if outcome is None:
            issues.append("outcome_missing_or_unknown")
        values["outcome"] = outcome
        if outcome == "win":
            if fighter_1_id is not None and fighter_1_id != fighter_2_id:
                values["winner_fighter_id"] = fighter_1_id
            else:
                issues.append("winner_fighter_id_missing")

        for index, name in enumerate(STAT_NAMES, start=2):
            first, second = _stat_pair(cells[index], name, issues)
            values[f"fighter_1_{name}"] = first
            values[f"fighter_2_{name}"] = second

        weight_class = cells[6].get_text(" ", strip=True) or None
        if weight_class is None:
            issues.append("weight_class_missing")
        values["weight_class"] = weight_class
        values["is_title_fight"] = any(
            image.get("alt", "").casefold() == "title fight"
            for image in cells[6].select("img")
        )

        method_parts = [part.get_text(" ", strip=True) for part in cells[7].select("p")]
        if not method_parts or not method_parts[0]:
            issues.append("method_missing")
        if len(method_parts) > 2:
            issues.append("method_parts_unexpected")
        values["method"] = (method_parts[0] or None) if method_parts else None
        values["method_detail"] = (method_parts[1] or None) if len(method_parts) > 1 else None

        round_text = cells[8].get_text(" ", strip=True)
        if round_text.isdecimal() and int(round_text) > 0:
            values["finish_round"] = int(round_text)
        else:
            issues.append("finish_round_invalid")

        time_text = cells[9].get_text(" ", strip=True)
        time_match = FINISH_TIME_PATTERN.fullmatch(time_text)
        if time_match:
            values["finish_time_seconds"] = int(time_match[1]) * 60 + int(time_match[2])
        else:
            issues.append("finish_time_invalid")

    return BoutSummary(
        fight_id=fight_id,
        fighter_1_id=fighter_1_id,
        fighter_1_name=fighter_1_name,
        fighter_2_id=fighter_2_id,
        fighter_2_name=fighter_2_name,
        parse_issues=tuple(issues),
        **values,
    )


def parse_bout_summary(html: str) -> list[BoutSummary]:
    """Return fight summaries in event-page order, including incomplete rows."""
    links = parse_bout_links(html)
    rows = BeautifulSoup(html, "html.parser").select(
        "tr.row-clickable, tr.js-fight-details-click"
    )
    return [_parse_row(link.fight_id, row) for link, row in zip(links, rows, strict=True)]
