"""Contribution room and over-contribution tracking for TFSA, RRSP and FHSA.

All money is in integer cents so the Python and the JavaScript port
(docs/roomcheck.js) give identical answers.

Each account is a small state machine. Every 1 January it gains that year's
new room; each contribution uses room first and anything beyond becomes
"excess"; withdrawals follow each account's own rules. The CRA charges 1% a
month on the highest excess in each month (for an RRSP, only on the part
above the $2,000 buffer), so we keep a timeline of the excess and take the
highest value in every month.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import limits

ACCOUNTS = ("tfsa", "rrsp", "fhsa")
KINDS = ("contribution", "withdrawal")


@dataclass(frozen=True)
class Event:
    date: date
    account: str
    kind: str
    amount: int  # cents, always positive

    def __post_init__(self):
        if self.account not in ACCOUNTS:
            raise ValueError(f"unknown account {self.account!r}; use one of {', '.join(ACCOUNTS)}")
        if self.kind not in KINDS:
            raise ValueError(f"unknown type {self.kind!r}; use contribution or withdrawal")
        if self.amount <= 0:
            raise ValueError("amount must be positive")


@dataclass
class Profile:
    birth_year: int
    resident_since: int | None = None          # year you became a Canadian resident; None = always
    nonresident_years: list[int] = field(default_factory=list)
    tfsa_opening: tuple[int, int] | None = None  # (year, room in cents on 1 Jan) from CRA My Account
    rrsp_opening: tuple[int, int] | None = None  # (year, deduction limit in cents) from your Notice of Assessment
    earned_income: dict[int, int] = field(default_factory=dict)       # year -> cents
    pension_adjustment: dict[int, int] = field(default_factory=dict)  # year -> cents
    fhsa_opened: int | None = None


def pct18(cents: int) -> int:
    """18% of an amount in cents, rounded to the nearest cent (half up)."""
    return (cents * 18 + 50) // 100


def penalty(excess: int) -> int:
    """1% of an excess in cents, rounded half up."""
    return (excess + 50) // 100


# ----------------------------------------------------------------- accounts

class _Tfsa:
    """Room is added back for withdrawals, but only on 1 January of the next
    year. A withdrawal in the same year does reduce an existing excess; that
    part (the "qualifying portion") is not added back to room later."""
    buffer = 0

    def __init__(self, p: Profile):
        self.p = p
        self.avail = 0
        self.excess = 0
        self.addback = 0
        self.first_year = p.tfsa_opening[0] if p.tfsa_opening else self._first_eligible()

    def _first_eligible(self) -> int:
        start = max(limits.TFSA_FIRST_YEAR, self.p.birth_year + 18)
        if self.p.resident_since is not None:
            start = max(start, self.p.resident_since)
        return start

    def eligible(self, y: int) -> bool:
        if y - self.p.birth_year < 18 or y < limits.TFSA_FIRST_YEAR:
            return False
        if self.p.resident_since is not None and y < self.p.resident_since:
            return False
        return y not in self.p.nonresident_years

    def start_year(self, y: int) -> int:
        if self.p.tfsa_opening and y == self.p.tfsa_opening[0]:
            self.avail, self.excess, self.addback = self.p.tfsa_opening[1], 0, 0
            return self.p.tfsa_opening[1]
        new = limits.tfsa_limit(y) * 100 if self.eligible(y) else 0
        raw = self.avail + new + self.addback - self.excess
        self.addback = 0
        self.avail, self.excess = max(raw, 0), max(-raw, 0)
        return new

    def contribute(self, c: int):
        use = min(c, self.avail)
        self.avail -= use
        self.excess += c - use

    def withdraw(self, w: int):
        qualifying = min(w, self.excess)
        self.excess -= qualifying
        self.addback += w - qualifying


class _Rrsp:
    """New room each year is 18% of last year's earned income, capped at the
    annual dollar limit, minus last year's pension adjustment. Unused room
    carries forward forever. Withdrawals never give room back, but taking out
    an over-contribution does remove that excess."""
    buffer = limits.RRSP_BUFFER * 100

    def __init__(self, p: Profile):
        self.p = p
        self.avail = 0
        self.excess = 0
        if p.rrsp_opening:
            self.first_year = p.rrsp_opening[0]
        elif p.earned_income:
            self.first_year = min(p.earned_income) + 1
        else:
            self.first_year = None

    def new_room(self, y: int) -> int:
        income = self.p.earned_income.get(y - 1, 0)
        pa = self.p.pension_adjustment.get(y - 1, 0)
        return min(pct18(income), limits.rrsp_limit(y) * 100) - pa

    def start_year(self, y: int) -> int:
        if self.p.rrsp_opening and y == self.p.rrsp_opening[0]:
            new = self.p.rrsp_opening[1]
            raw = new - self.excess
        else:
            new = self.new_room(y)
            raw = self.avail + new - self.excess
        self.avail, self.excess = max(raw, 0), max(-raw, 0)
        return new

    def contribute(self, c: int):
        use = min(c, self.avail)
        self.avail -= use
        self.excess += c - use

    def withdraw(self, w: int):
        self.excess -= min(w, self.excess)


class _Fhsa:
    """$8,000 of new room a year from the year you open the account, plus up
    to $8,000 of last year's unused room, never more than $40,000 in total.
    Withdrawals don't give room back; withdrawing an over-contribution removes
    the excess and doesn't count towards the lifetime limit."""
    buffer = 0

    def __init__(self, p: Profile):
        self.p = p
        self.first_year = p.fhsa_opened
        self.avail = 0
        self.excess = 0
        self.lifetime = 0
        self.started = False

    def start_year(self, y: int) -> int:
        carry = min(self.avail, limits.FHSA_CARRY_MAX * 100) if self.started else 0
        self.started = True
        room = min(limits.FHSA_ANNUAL * 100 + carry, max(limits.FHSA_LIFETIME * 100 - self.lifetime, 0))
        new = max(room - carry, 0)
        raw = room - self.excess
        self.avail, self.excess = max(raw, 0), max(-raw, 0)
        return new

    def contribute(self, c: int):
        self.lifetime += c
        use = min(c, self.avail)
        self.avail -= use
        self.excess += c - use

    def withdraw(self, w: int):
        q = min(w, self.excess)
        self.excess -= q
        self.lifetime -= q


_STATES = {"tfsa": _Tfsa, "rrsp": _Rrsp, "fhsa": _Fhsa}


# ------------------------------------------------------------------- driver

def track(account: str, profile: Profile, events: list[Event], as_of: date) -> dict | None:
    """Run one account from its first year up to `as_of`. Returns None if
    there is nothing to track (for example no FHSA)."""
    st = _STATES[account](profile)
    if st.first_year is None:
        return None
    first = st.first_year
    mine = sorted((e for e in events if e.account == account), key=lambda e: e.date)
    warnings = []
    early = [e for e in mine if e.date.year < first]
    if early:
        warnings.append(
            f"{len(early)} {account.upper()} transaction(s) before {first} were ignored "
            f"(they're already counted in your starting room, or the account didn't exist yet)."
        )
    if account == "tfsa":
        for e in mine:
            if e.kind == "contribution" and e.date.year >= first and not st.eligible(e.date.year) \
                    and (e.date.year - profile.birth_year) >= 18:
                warnings.append(
                    f"TFSA contribution on {e.date.isoformat()} was made while non-resident; "
                    f"the CRA charges a separate 1%/month tax on those until withdrawn."
                )
    mine = [e for e in mine if first <= e.date.year and e.date <= as_of]

    years, snaps = [], []  # snaps: (date, excess, room) after each change
    i = 0
    for y in range(first, as_of.year + 1):
        new = st.start_year(y)
        snaps.append((date(y, 1, 1), st.excess, st.avail))
        row = {"year": y, "new_room": new, "room_jan1": st.avail, "excess_jan1": st.excess,
               "contributions": 0, "withdrawals": 0}
        while i < len(mine) and mine[i].date.year == y:
            e = mine[i]
            if e.kind == "contribution":
                st.contribute(e.amount)
                row["contributions"] += e.amount
            else:
                st.withdraw(e.amount)
                row["withdrawals"] += e.amount
            snaps.append((e.date, st.excess, st.avail))
            i += 1
        row["room_end"] = st.avail
        row["excess_end"] = st.excess
        years.append(row)

    # Highest excess in each calendar month, and where things stood at month end.
    months, timeline, j, current, room = [], [], 0, 0, 0
    y, m = first, 1
    while (y, m) <= (as_of.year, as_of.month):
        if j < len(snaps) and snaps[j][0] == date(y, m, 1) and m == 1:
            # The 1 January top-up happens at the very start of the month,
            # so December's excess never carries into January.
            current, room = snaps[j][1], snaps[j][2]
            j += 1
        highest = current
        while j < len(snaps) and (snaps[j][0].year, snaps[j][0].month) == (y, m):
            current, room = snaps[j][1], snaps[j][2]
            highest = max(highest, current)
            j += 1
        timeline.append({"month": f"{y:04d}-{m:02d}", "room": room, "excess": current, "highest": highest})
        taxable = max(highest - st.buffer, 0)
        if taxable > 0:
            months.append({"month": f"{y:04d}-{m:02d}", "excess": highest, "penalty": penalty(taxable)})
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)

    # What 1 January next year looks like if nothing else happens.
    nxt = copy.copy(st)
    nxt.start_year(as_of.year + 1)

    return {
        "account": account,
        "as_of": as_of.isoformat(),
        "room": st.avail,
        "excess": st.excess,
        "buffer": st.buffer,
        "years": years,
        "penalty_months": months,
        "total_penalty": sum(r["penalty"] for r in months),
        "warnings": warnings,
        "timeline": timeline,
        "pending_addback": getattr(st, "addback", 0),
        "next_year": {"year": as_of.year + 1, "room": nxt.avail, "excess": nxt.excess},
    }


def track_all(profile: Profile, events: list[Event], as_of: date) -> dict:
    out = {}
    for a in ACCOUNTS:
        r = track(a, profile, events, as_of)
        if r is not None:
            out[a] = r
    return out


def what_if(account: str, profile: Profile, events: list[Event], plan: list[Event], as_of: date) -> dict | None:
    """Try out future contributions and withdrawals before making them.

    Returns the account tracked to six months after the last planned step, plus a
    verdict for each planned transaction: where you'd stand right after it."""
    past = [e for e in events if e.date <= as_of]
    mine = sorted((e for e in plan if e.account == account and e.date > as_of), key=lambda e: e.date)
    # Play the plan forward six months past its last step, so you can see
    # what the next 1 January does to it.
    last = max([as_of] + [e.date for e in mine])
    y, m = divmod(last.year * 12 + last.month - 1 + 7, 12)
    end = date(y, m + 1, 1) - timedelta(days=1)
    result = track(account, profile, past + mine, end)
    if result is None:
        return None
    steps = []
    for i, e in enumerate(mine):
        before = track(account, profile, past + mine[:i], e.date)
        r = track(account, profile, past + mine[: i + 1], e.date)
        taxable = max(r["excess"] - r["buffer"], 0)
        steps.append({
            "date": e.date.isoformat(), "kind": e.kind, "amount": e.amount,
            "room_before": before["room"], "room_after": r["room"], "excess_after": r["excess"],
            "ok": taxable == 0, "monthly_penalty": penalty(taxable),
        })
    return {"result": result, "steps": steps}
