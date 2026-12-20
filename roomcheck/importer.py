"""Turn a bank or brokerage CSV export into RoomCheck transactions.

Exports differ, but almost all have a date, some kind of description or
transaction type, and an amount (or separate debit/credit columns). We find
those columns by name, keep the rows that are contributions or withdrawals,
and skip everything else (trades, dividends, interest, fees) with a reason, so
you can see exactly what was and wasn't counted.

Rows that only say "transfer" are skipped on purpose: a direct transfer from
one TFSA to another doesn't use or create room, but a withdrawal followed by a
new deposit does. Those are worth checking by hand.

docs/roomcheck.js has the same logic for the web page; the parity test keeps
them identical.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date

from .engine import ACCOUNTS, Event
from .io import to_cents

DATE_COLS = ["date", "transaction date", "trade date", "settlement date", "process date", "posted date",
             "posting date", "effective date"]
AMOUNT_COLS = ["amount", "net amount", "amount (cad)", "cad amount", "value", "total"]
CREDIT_COLS = ["credit", "deposit", "deposits", "money in", "paid in"]
DEBIT_COLS = ["debit", "withdrawal", "withdrawals", "money out", "paid out"]
DESC_COLS = ["type", "transaction type", "activity type", "action", "transaction", "description", "details",
             "activity", "memo", "narrative"]
ACCOUNT_COLS = ["account", "account type", "account name", "account number", "plan", "plan type"]

SKIP_WORDS = [
    ("transfer", "transfer between accounts or institutions (doesn't change room if it was a direct transfer; check by hand)"),
    ("dividend", "dividend"), ("interest", "interest"), ("distribution", "distribution"),
    ("buy", "trade"), ("sell", "trade"), ("bought", "trade"), ("sold", "trade"), ("trade", "trade"),
    ("fee", "fee"), ("tax", "tax withholding"), ("reinvest", "reinvestment"), ("split", "stock split"),
]
CONTRIB_WORDS = ["contribution", "contrib", "deposit", "cont ", "lump sum", "pac ", "pre-authorized", "preauthorized"]
WITHDRAW_WORDS = ["withdrawal", "withdraw", "wdl", "redemption", "payout"]

MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def _norm(h: str) -> str:
    return re.sub(r"\s+", " ", (h or "").strip().lower().replace("_", " "))


def _pick(headers: list[str], names: list[str]) -> int:
    for n in names:
        if n in headers:
            return headers.index(n)
    return -1


def account_from_text(text: str) -> str | None:
    t = " " + _norm(text) + " "
    if "fhsa" in t or "first home" in t:
        return "fhsa"
    if "tfsa" in t or "tax-free" in t or "tax free" in t or "celi" in t:
        return "tfsa"
    if "rrsp" in t or " rsp" in t or "retirement savings" in t or "reer" in t:
        return "rrsp"
    return None


def _day_first(values: list[str]) -> bool:
    """For a/b/yyyy dates: day first if any first part is above 12."""
    for v in values:
        m = re.match(r"^\s*(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", v)
        if m and int(m.group(1)) > 12:
            return True
    return False


def parse_date(text: str, day_first: bool = False) -> date:
    t = text.strip()
    m = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", t)
    if m:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", t)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return date(y, b, a) if day_first else date(y, a, b)
    m = re.match(r"^(\d{1,2})[ -]([A-Za-z]{3})[A-Za-z]*\.?[ ,-]*(\d{4})", t)
    if m and m.group(2).lower() in MONTHS:
        return date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
    m = re.match(r"^([A-Za-z]{3})[A-Za-z]*\.? (\d{1,2}),? (\d{4})", t)
    if m and m.group(1).lower() in MONTHS:
        return date(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2)))
    raise ValueError(f"can't read date {text!r}")


def _cents_or_none(text: str) -> int | None:
    t = (text or "").strip().replace("(", "-").replace(")", "")
    if t in ("", "-"):
        return None
    try:
        return to_cents(t)
    except ValueError:
        return None


def import_csv(text: str, default_account: str | None = None) -> dict:
    """Returns {"events": [Event], "skipped": [{"line", "reason", "text"}], "columns": {...}}."""
    if default_account is not None and default_account not in ACCOUNTS:
        raise ValueError(f"unknown account {default_account!r}")
    rows = [r for r in csv.reader(io.StringIO(text.lstrip("\ufeff"))) if any(c.strip() for c in r)]
    if not rows:
        raise ValueError("the file is empty")
    headers = [_norm(h) for h in rows[0]]
    col = {
        "date": _pick(headers, DATE_COLS),
        "amount": _pick(headers, AMOUNT_COLS),
        "credit": _pick(headers, CREDIT_COLS),
        "debit": _pick(headers, DEBIT_COLS),
        "account": _pick(headers, ACCOUNT_COLS),
    }
    desc_cols = [i for i, h in enumerate(headers) if h in DESC_COLS]
    if col["date"] < 0:
        raise ValueError("couldn't find a date column")
    if col["amount"] < 0 and col["credit"] < 0 and col["debit"] < 0:
        raise ValueError("couldn't find an amount column")
    body = rows[1:]
    cell = lambda r, i: r[i].strip() if 0 <= i < len(r) else ""  # noqa: E731
    day_first = _day_first([cell(r, col["date"]) for r in body])

    events, skipped = [], []
    for n, r in enumerate(body, start=2):
        raw = ",".join(c.strip() for c in r)
        desc = " ".join(cell(r, i) for i in desc_cols)
        d = " " + _norm(desc) + " "
        try:
            when = parse_date(cell(r, col["date"]), day_first)
        except ValueError:
            skipped.append({"line": n, "reason": "no readable date", "text": raw})
            continue
        account = account_from_text(cell(r, col["account"])) if col["account"] >= 0 else None
        account = account or account_from_text(desc) or default_account
        if account is None:
            skipped.append({"line": n, "reason": "can't tell if this is a TFSA, RRSP or FHSA (pick a default account)", "text": raw})
            continue

        amount = _cents_or_none(cell(r, col["amount"])) if col["amount"] >= 0 else None
        credit = _cents_or_none(cell(r, col["credit"])) if col["credit"] >= 0 else None
        debit = _cents_or_none(cell(r, col["debit"])) if col["debit"] >= 0 else None

        kind = None
        if any(w in d for w in CONTRIB_WORDS):
            kind = "contribution"
        elif any(w in d for w in WITHDRAW_WORDS):
            kind = "withdrawal"
        reason = next((why for w, why in SKIP_WORDS if re.search(r"\b" + w, d)), None)
        if reason and kind is None:
            skipped.append({"line": n, "reason": reason, "text": raw})
            continue
        if kind is None and not desc_cols:
            # No description at all: fall back to the sign / column the money is in.
            if credit:
                kind = "contribution"
            elif debit:
                kind = "withdrawal"
            elif amount:
                kind = "contribution" if amount > 0 else "withdrawal"
        if kind is None:
            skipped.append({"line": n, "reason": "not a contribution or withdrawal", "text": raw})
            continue
        value = next((abs(v) for v in (amount, credit, debit) if v), 0)
        if value <= 0:
            skipped.append({"line": n, "reason": "no amount", "text": raw})
            continue
        events.append(Event(when, account, kind, value))
    return {"events": events, "skipped": skipped,
            "columns": {k: (rows[0][v].strip() if v >= 0 else None) for k, v in col.items()}
            | {"description": [rows[0][i].strip() for i in desc_cols]}}


def to_roomcheck_csv(events: list[Event]) -> str:
    lines = ["date,account,type,amount"]
    for e in sorted(events, key=lambda e: e.date):
        lines.append(f"{e.date.isoformat()},{e.account},{e.kind},{e.amount // 100}.{e.amount % 100:02d}")
    return "\n".join(lines) + "\n"
