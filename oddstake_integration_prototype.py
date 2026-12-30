"""
Oddstake integration prototype for Football Matchup Lab.

This module parses the two HTML row structures supplied by the user.
It deliberately does NOT fetch Oddstake pages. Automated collection/reuse
permission is still pending; live retrieval should only be enabled after
Oddstake confirms the permitted access method and rate limits.

Install:
    pip install beautifulsoup4

Run self-tests:
    python oddstake_integration_prototype.py
"""
from __future__ import annotations

from datetime import datetime
from typing import Any
import math
import re

from bs4 import BeautifulSoup


def _text(node: Any) -> str | None:
    if node is None:
        return None
    value = node.get_text(" ", strip=True)
    return value or None


def _decimal(cell: Any) -> float | None:
    if cell is None:
        return None
    node = cell.select_one(".format_eu")
    raw = _text(node) if node else _text(cell)
    if not raw:
        return None
    try:
        value = float(raw.replace(",", "."))
        return value if math.isfinite(value) and value > 1.0 else None
    except (TypeError, ValueError):
        return None


def _bookmaker(cell: Any) -> str | None:
    if cell is None:
        return None
    link = cell.select_one("a[title]")
    return (link.get("title") or "").strip() or None if link else None


def parse_main_odds_row(row: Any, competition: str | None = None) -> dict | None:
    """Parse one <tr class='codd'> from Oddstake's main odds table."""
    if isinstance(row, str):
        soup = BeautifulSoup(row, "html.parser")
        row = soup.select_one("tr.codd")
    if row is None:
        return None

    home_cell = row.select_one("td.risk")
    draw_cell = row.select_one("td.odd")
    away_cell = row.select_one("td.mod")
    home_team = _text(row.select_one("td.homet"))
    away_team = _text(row.select_one("td.awayt"))
    if not home_team or not away_team:
        return None

    percents = row.select("td.perc")
    pct = []
    for cell in percents[:2]:
        raw = _text(cell)
        match = re.search(r"(\d+(?:\.\d+)?)\s*%", raw or "")
        pct.append(float(match.group(1)) if match else None)
    while len(pct) < 2:
        pct.append(None)

    link = row.select_one("td.homet a[href]")
    match_url = link.get("href") if link else None
    date_iso = None
    if match_url:
        date_match = re.search(r"/(\d{1,2})-([a-z]{3})-(\d{4})/?$", match_url, re.I)
        if date_match:
            try:
                date_iso = datetime.strptime(
                    "-".join(date_match.groups()), "%d-%b-%Y"
                ).date().isoformat()
            except ValueError:
                pass

    return {
        "home_team": home_team,
        "away_team": away_team,
        "competition": competition,
        "kickoff_label": _text(row.select_one("td.time")),
        "match_date": date_iso,
        "home_odds": _decimal(home_cell),
        "draw_odds": _decimal(draw_cell),
        "away_odds": _decimal(away_cell),
        "home_bookmaker": _bookmaker(home_cell),
        "draw_bookmaker": _bookmaker(draw_cell),
        "away_bookmaker": _bookmaker(away_cell),
        "home_percentage": pct[0],
        "away_percentage": pct[1],
        "oddstake_prediction": _text(row.select_one("td.prediction")),
        "match_url": match_url,
        "source": "Oddstake",
        "odds_timestamp_utc": None,  # populate only when live retrieval is authorized
    }


def parse_dropping_cell(cell: Any) -> dict | None:
    """Parse previous/current prices and movement from one td.doodds cell."""
    if isinstance(cell, str):
        soup = BeautifulSoup(cell, "html.parser")
        cell = soup.select_one("td.doodds")
    if cell is None:
        return None

    strong = cell.select_one("strong")
    if strong is None:
        return None

    # The supplied markup has a text node before <br><strong>new price</strong>.
    text_parts = [str(x).strip() for x in cell.contents if isinstance(x, str) and str(x).strip()]
    previous_raw = text_parts[0] if text_parts else None

    def to_price(raw):
        try:
            price = float(str(raw).replace(",", "."))
            return price if math.isfinite(price) and price > 1.0 else None
        except (TypeError, ValueError):
            return None

    previous = to_price(previous_raw)
    current = to_price(_text(strong))
    if previous is None or current is None:
        return None

    image = cell.select_one("img")
    image_src = (image.get("src") or "").lower() if image else ""
    if "ua.png" in image_src:
        direction = "UP"
    elif "da.png" in image_src:
        direction = "DOWN"
    else:
        direction = "UNKNOWN"

    # Movement is calculated from prices; image is retained as source signal.
    if current > previous:
        calculated = "UP"
    elif current < previous:
        calculated = "DOWN"
    else:
        calculated = "UNCHANGED"

    return {
        "previous_odds": previous,
        "current_odds": current,
        "movement_icon": direction,
        "movement_calculated": calculated,
        "movement_consistent": direction in ("UNKNOWN", calculated),
    }


def parse_dropping_row(row: Any, competition: str | None = None) -> dict | None:
    """Parse one match row from Oddstake's Dropping Odds table."""
    if isinstance(row, str):
        soup = BeautifulSoup(row, "html.parser")
        row = soup.select_one("tr")
    if row is None:
        return None

    team_link = row.select_one("td.doteams a[href]")
    teams = _text(team_link)
    if not teams or " v " not in teams:
        return None
    home_team, away_team = [part.strip() for part in teams.split(" v ", 1)]

    cells = row.select("td.doodds")
    if len(cells) != 3:
        return None
    parsed = [parse_dropping_cell(cell) for cell in cells]
    if any(item is None for item in parsed):
        return None

    kickoff = _text(row.select_one("td.doteams em"))
    match_url = team_link.get("href") if team_link else None
    date_iso = None
    if match_url:
        match = re.search(r"/(\d{1,2})-([a-z]{3})-(\d{4})/?$", match_url, re.I)
        if match:
            try:
                date_iso = datetime.strptime("-".join(match.groups()), "%d-%b-%Y").date().isoformat()
            except ValueError:
                pass

    return {
        "home_team": home_team,
        "away_team": away_team,
        "competition": competition,
        "kickoff_label": kickoff,
        "match_date": date_iso,
        "home": parsed[0],
        "draw": parsed[1],
        "away": parsed[2],
        "match_url": match_url,
        "source": "Oddstake Dropping Odds",
    }


def normalized_1x2_probabilities(home: float, draw: float, away: float) -> dict:
    """Convert valid decimal prices to margin-normalized implied probabilities."""
    prices = [float(home), float(draw), float(away)]
    if any(not math.isfinite(x) or x <= 1.0 for x in prices):
        raise ValueError("All three decimal odds must be finite and greater than 1.0")
    implied = [1.0 / x for x in prices]
    total = sum(implied)
    return {
        "home": implied[0] / total,
        "draw": implied[1] / total,
        "away": implied[2] / total,
        "overround": total - 1.0,
    }


def _self_test() -> None:
    main_html = """<tr class="codd">
    <td class="time">19 Jan 17:45</td>
    <td class="homet"><a href="https://oddstake.com/odds/champions-league---league-phase/bodo%7Cglimt/atl.-madrid/19-jan-2027/">Bodo/Glimt</a></td>
    <td class="perc" title="WIN % CHANCE"><span>19%</span></td>
    <td class="risk hlink cbet365"><a title="Bet365"><span class="format_uk">19/5</span><span class="format_eu">3.80</span></a></td>
    <td class="odd"><a title="Bet365"><span class="format_uk">4.00</span><span class="format_eu">4.00</span></a></td>
    <td class="mod alink cbet365"><a title="Bet365"><span class="format_uk">9/5</span><span class="format_eu">1.80</span></a></td>
    <td class="perc" title="WIN % CHANCE"><span>40%</span></td>
    <td class="awayt"><a>Atl. Madrid</a></td>
    <td class="prediction avoid">AWAY DNB</td></tr>"""
    main = parse_main_odds_row(main_html, "Champions League - League Phase")
    assert main["home_odds"] == 3.8 and main["draw_odds"] == 4.0 and main["away_odds"] == 1.8
    assert main["home_bookmaker"] == main["draw_bookmaker"] == main["away_bookmaker"] == "Bet365"
    assert main["match_date"] == "2027-01-19"

    dropping_html = """<tr>
    <td class="doteams"><a href="https://oddstake.com/dropping/premier-league/coventry/brentford/30-dec-2026/">Coventry v Brentford</a><br><em><b>TODAY 19:30</b></em></td>
    <td class="doodds ndrop">3.9<br><strong>4.4</strong><img src="..//res/ua.png" class="uparrow"></td>
    <td class="doodds ndrop">3.9<br><strong>4.1</strong><img src="..//res/ua.png" class="uparrow"></td>
    <td class="doodds ndrop">1.83<br><strong>1.75</strong><img src="..//res/da.png" class="bounce"></td>
    </tr>"""
    dropping = parse_dropping_row(dropping_html, "England: Premier League")
    assert dropping["home"]["previous_odds"] == 3.9
    assert dropping["home"]["current_odds"] == 4.4
    assert dropping["away"]["movement_calculated"] == "DOWN"
    assert dropping["match_date"] == "2026-12-30"

    probs = normalized_1x2_probabilities(3.8, 4.0, 1.8)
    assert round(sum(probs[k] for k in ("home", "draw", "away")), 10) == 1.0
    print("Oddstake parser self-tests passed.")
    print("Main odds:", main)
    print("Dropping odds:", dropping)
    print("Normalized market probabilities:", probs)


if __name__ == "__main__":
    _self_test()
