"""Parse the four statistical tables on a UFCStats fight-details page."""

from dataclasses import dataclass
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from ufc_ingest.bouts.parser import FIGHT_ID_PATTERN


BASE_URL = "https://ufcstats.com/"
PAIR_PATTERN = re.compile(r"^(\d+)\s+of\s+(\d+)$")
TIME_PATTERN = re.compile(r"^(\d+):([0-5]\d)$")
ROUND_PATTERN = re.compile(r"^Round\s+(\d+)$", re.IGNORECASE)
MISSING = {"--", "---"}
STRIKE_SPLITS = ("head", "body", "leg", "distance", "clinch", "ground")
UNAVAILABLE_MESSAGE = "Round-by-round stats not currently available."


class FightDetailsParseError(ValueError):
    pass


def fight_stats_unavailable(html: str) -> bool:
    """Recognize a complete UFCStats fight page that explicitly lacks round stats."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    if not title.endswith("| UFC Stats"):
        return False
    if UNAVAILABLE_MESSAGE not in soup.get_text(" ", strip=True):
        return False
    links = soup.select('a[href*="fighter-details/"]')
    try:
        fighter_ids = {_fighter_id_and_name(link)[0] for link in links}
    except FightDetailsParseError:
        return False
    return len(fighter_ids) == 2


@dataclass(frozen=True)
class Metrics:
    knockdowns: int | None = None
    sig_str_landed: int | None = None
    sig_str_attempted: int | None = None
    total_str_landed: int | None = None
    total_str_attempted: int | None = None
    takedowns_landed: int | None = None
    takedowns_attempted: int | None = None
    submission_attempts: int | None = None
    reversals: int | None = None
    control_seconds: int | None = None
    head_landed: int | None = None
    head_attempted: int | None = None
    body_landed: int | None = None
    body_attempted: int | None = None
    leg_landed: int | None = None
    leg_attempted: int | None = None
    distance_landed: int | None = None
    distance_attempted: int | None = None
    clinch_landed: int | None = None
    clinch_attempted: int | None = None
    ground_landed: int | None = None
    ground_attempted: int | None = None


@dataclass(frozen=True)
class FighterDetail:
    fighter_id: str
    fighter_name: str
    fighter_order: int
    metrics: Metrics
    round_number: int | None = None


@dataclass(frozen=True)
class ParsedFightDetails:
    fight_id: str
    totals: tuple[FighterDetail, FighterDetail]
    rounds: tuple[FighterDetail, ...]

    @property
    def round_count(self) -> int:
        return len({row.round_number for row in self.rounds})


def _fighter_id_and_name(link) -> tuple[str, str]:
    url = urlparse(urljoin(BASE_URL, str(link.get("href", ""))))
    parts = url.path.strip("/").split("/")
    if (
        url.scheme not in {"http", "https"}
        or url.hostname not in {"ufcstats.com", "www.ufcstats.com"}
        or len(parts) != 2
        or parts[0] != "fighter-details"
        or not FIGHT_ID_PATTERN.fullmatch(parts[1])
    ):
        raise FightDetailsParseError(f"Invalid fighter URL: {link.get('href')!r}")
    name = link.get_text(" ", strip=True)
    if not name:
        raise FightDetailsParseError(f"Missing fighter name for {parts[1]}")
    return parts[1], name


def _cells_and_fighters(row, expected_cells: int) -> tuple[list, tuple[tuple[str, str], tuple[str, str]]]:
    cells = row.find_all("td", recursive=False)
    if len(cells) != expected_cells:
        raise FightDetailsParseError(
            f"Expected {expected_cells} stat cells, found {len(cells)}"
        )
    links = cells[0].select('a[href*="/fighter-details/"]')
    if len(links) != 2:
        raise FightDetailsParseError(f"Expected two fighter links, found {len(links)}")
    fighters = (_fighter_id_and_name(links[0]), _fighter_id_and_name(links[1]))
    if fighters[0][0] == fighters[1][0]:
        raise FightDetailsParseError("Fight table repeats the same fighter ID")
    return cells, fighters


def _paired_text(cell) -> tuple[str, str]:
    values = [p.get_text(" ", strip=True) for p in cell.select("p")]
    if len(values) != 2:
        raise FightDetailsParseError(f"Expected two fighter values, found {len(values)}")
    return values[0], values[1]


def _count(value: str) -> int | None:
    if value in MISSING:
        return None
    if not value.isdecimal():
        raise FightDetailsParseError(f"Invalid count: {value!r}")
    return int(value)


def _landed_attempted(value: str) -> tuple[int | None, int | None]:
    if value in MISSING:
        return None, None
    match = PAIR_PATTERN.fullmatch(value)
    if not match:
        raise FightDetailsParseError(f"Invalid landed/attempted value: {value!r}")
    landed, attempted = int(match[1]), int(match[2])
    if landed > attempted:
        raise FightDetailsParseError(f"Landed exceeds attempted: {value!r}")
    return landed, attempted


def _duration(value: str) -> int | None:
    if value in MISSING:
        return None
    match = TIME_PATTERN.fullmatch(value)
    if not match:
        raise FightDetailsParseError(f"Invalid control duration: {value!r}")
    return int(match[1]) * 60 + int(match[2])


def _parse_general_row(row) -> dict[str, tuple[str, int, dict[str, int | None]]]:
    cells, fighters = _cells_and_fighters(row, 10)
    data = {fighter_id: (name, order, {}) for order, (fighter_id, name) in enumerate(fighters, 1)}
    count_columns = {1: "knockdowns", 7: "submission_attempts", 8: "reversals"}
    pair_columns = {2: "sig_str", 4: "total_str", 5: "takedowns"}
    for index, field in count_columns.items():
        for (fighter_id, _), value in zip(fighters, _paired_text(cells[index]), strict=True):
            data[fighter_id][2][field] = _count(value)
    for index, field in pair_columns.items():
        for (fighter_id, _), value in zip(fighters, _paired_text(cells[index]), strict=True):
            landed, attempted = _landed_attempted(value)
            data[fighter_id][2][f"{field}_landed"] = landed
            data[fighter_id][2][f"{field}_attempted"] = attempted
    for (fighter_id, _), value in zip(fighters, _paired_text(cells[9]), strict=True):
        data[fighter_id][2]["control_seconds"] = _duration(value)
    _paired_text(cells[3])  # Source percentages are derivable from counts.
    _paired_text(cells[6])
    return data


def _parse_significant_row(row) -> dict[str, tuple[str, int, dict[str, int | None]]]:
    cells, fighters = _cells_and_fighters(row, 9)
    data = {fighter_id: (name, order, {}) for order, (fighter_id, name) in enumerate(fighters, 1)}
    for index, field in {1: "sig_str", **dict(enumerate(STRIKE_SPLITS, 3))}.items():
        for (fighter_id, _), value in zip(fighters, _paired_text(cells[index]), strict=True):
            landed, attempted = _landed_attempted(value)
            data[fighter_id][2][f"{field}_landed"] = landed
            data[fighter_id][2][f"{field}_attempted"] = attempted
    _paired_text(cells[2])
    return data


def _table_kind(table) -> tuple[str, str] | None:
    first_row = table.find("tr")
    if first_row is None:
        return None
    headers = {cell.get_text(" ", strip=True).casefold() for cell in first_row.select("th")}
    if "kd" in headers:
        category = "general"
    elif "head" in headers:
        category = "significant"
    else:
        return None
    scope = "round" if "js-fight-table" in table.get("class", []) else "total"
    return category, scope


def _total_row(table, parser):
    rows = table.select("tbody tr.b-fight-details__table-row")
    if len(rows) != 1:
        raise FightDetailsParseError(f"Expected one totals row, found {len(rows)}")
    return parser(rows[0])


def _round_rows(table, parser) -> dict[int, dict]:
    rounds: dict[int, dict] = {}
    current_round: int | None = None
    for row in table.select("tbody tr"):
        header = row.find("th")
        if header is not None:
            match = ROUND_PATTERN.fullmatch(header.get_text(" ", strip=True))
            if not match:
                raise FightDetailsParseError("Unexpected round header")
            current_round = int(match[1])
            if current_round < 1 or current_round in rounds:
                raise FightDetailsParseError(f"Duplicate or invalid round {current_round}")
        else:
            if current_round is None or current_round in rounds:
                raise FightDetailsParseError("Round data row has no unique round header")
            rounds[current_round] = parser(row)
            current_round = None
    if current_round is not None:
        raise FightDetailsParseError(f"Round {current_round} has no data row")
    if not rounds:
        raise FightDetailsParseError("No round statistics found")
    return rounds


def _merge_fighters(general: dict, significant: dict, order_from: dict | None = None,
                    round_number: int | None = None) -> tuple[FighterDetail, FighterDetail]:
    if set(general) != set(significant) or len(general) != 2:
        raise FightDetailsParseError("Fighter IDs differ between statistics tables")
    ordered = order_from or general
    result = []
    for fighter_id in ordered:
        general_name, _, general_metrics = general[fighter_id]
        _, _, significant_metrics = significant[fighter_id]
        for field in ("sig_str_landed", "sig_str_attempted"):
            if general_metrics[field] != significant_metrics[field]:
                raise FightDetailsParseError(
                    f"{field} differs between statistics tables for {fighter_id}"
                )
        metrics = Metrics(**(general_metrics | {
            key: value for key, value in significant_metrics.items()
            if not key.startswith("sig_str_")
        }))
        result.append(FighterDetail(
            fighter_id=fighter_id,
            fighter_name=general_name,
            fighter_order=ordered[fighter_id][1],
            metrics=metrics,
            round_number=round_number,
        ))
    return result[0], result[1]


def parse_fight_details(fight_id: str, html: str) -> ParsedFightDetails:
    """Require complete totals and matching round tables before accepting a page."""
    soup = BeautifulSoup(html, "html.parser")
    tables = {}
    for table in soup.select("table"):
        kind = _table_kind(table)
        if kind is not None:
            if kind in tables:
                raise FightDetailsParseError(f"Duplicate {kind} table")
            tables[kind] = table
    expected = {
        ("general", "total"), ("general", "round"),
        ("significant", "total"), ("significant", "round"),
    }
    if set(tables) != expected:
        raise FightDetailsParseError(f"Expected four statistics tables, found {sorted(tables)}")

    general_total = _total_row(tables[("general", "total")], _parse_general_row)
    significant_total = _total_row(tables[("significant", "total")], _parse_significant_row)
    totals = _merge_fighters(general_total, significant_total)

    general_rounds = _round_rows(tables[("general", "round")], _parse_general_row)
    significant_rounds = _round_rows(tables[("significant", "round")], _parse_significant_row)
    if set(general_rounds) != set(significant_rounds):
        raise FightDetailsParseError("Round numbers differ between statistics tables")
    for round_number in general_rounds:
        if set(general_rounds[round_number]) != set(general_total):
            raise FightDetailsParseError(
                f"Round {round_number} fighter IDs differ from fight totals"
            )
    rounds = tuple(
        fighter
        for round_number in sorted(general_rounds)
        for fighter in _merge_fighters(
            general_rounds[round_number], significant_rounds[round_number],
            order_from=general_total, round_number=round_number,
        )
    )
    return ParsedFightDetails(fight_id=fight_id, totals=totals, rounds=rounds)
