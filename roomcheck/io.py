"""Reading your profile (TOML) and transactions (CSV)."""
from __future__ import annotations

import csv
import tomllib
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .engine import Event, Profile

TYPE_ALIASES = {
    "contribution": "contribution", "contrib": "contribution", "deposit": "contribution", "c": "contribution",
    "withdrawal": "withdrawal", "withdraw": "withdrawal", "w": "withdrawal",
}


def to_cents(value) -> int:
    """'1,234.50', '$1234.5', 1234 -> 123450"""
    text = str(value).strip().replace(",", "").replace("$", "").replace(" ", "")
    try:
        d = Decimal(text)
    except InvalidOperation:
        raise ValueError(f"can't read amount {value!r}") from None
    return int((d * 100).quantize(Decimal(1), rounding="ROUND_HALF_UP"))


def parse_events(rows) -> list[Event]:
    events = []
    for n, row in enumerate(rows, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        if not any(row.values()):
            continue
        try:
            kind = TYPE_ALIASES.get(row.get("type", "").lower(), row.get("type", "").lower())
            events.append(Event(
                date=date.fromisoformat(row["date"]),
                account=row["account"].lower(),
                kind=kind,
                amount=to_cents(row["amount"]),
            ))
        except (KeyError, ValueError) as exc:
            raise ValueError(f"line {n}: {exc}") from None
    return events


def load_events(path: str | Path) -> list[Event]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return parse_events(csv.DictReader(f))


def _year_map(table) -> dict[int, int]:
    return {int(k): to_cents(v) for k, v in (table or {}).items()}


def _opening(section) -> tuple[int, int] | None:
    if "opening_year" in section and "opening_room" in section:
        return int(section["opening_year"]), to_cents(section["opening_room"])
    return None


def profile_from_dict(d: dict) -> Profile:
    if "birth_year" not in d:
        raise ValueError("profile needs birth_year")
    tfsa, rrsp, fhsa = d.get("tfsa", {}), d.get("rrsp", {}), d.get("fhsa", {})
    return Profile(
        birth_year=int(d["birth_year"]),
        resident_since=int(d["resident_since"]) if d.get("resident_since") else None,
        nonresident_years=[int(y) for y in d.get("nonresident_years", [])],
        tfsa_opening=_opening(tfsa),
        rrsp_opening=_opening(rrsp),
        earned_income=_year_map(rrsp.get("earned_income")),
        pension_adjustment=_year_map(rrsp.get("pension_adjustment")),
        fhsa_opened=int(fhsa["opened"]) if fhsa.get("opened") else None,
    )


def load_profile(path: str | Path) -> Profile:
    with open(path, "rb") as f:
        return profile_from_dict(tomllib.load(f))
