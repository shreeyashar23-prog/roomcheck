"""Command line: python -m roomcheck PROFILE.toml TRANSACTIONS.csv"""
from __future__ import annotations

import argparse
import sys
from datetime import date

from .engine import ACCOUNTS, Event, track, track_all
from .io import load_events, load_profile, to_cents

NAMES = {"tfsa": "TFSA", "rrsp": "RRSP", "fhsa": "FHSA"}


def money(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}${cents // 100:,}.{cents % 100:02d}"


def summary(r: dict) -> str:
    name = NAMES[r["account"]]
    if r["excess"] > 0:
        line = f"{name}: you're over by {money(r['excess'])}."
        taxable = max(r["excess"] - r["buffer"], 0)
        if taxable:
            line += f" That costs {money((taxable + 50) // 100)} a month until you withdraw it."
        else:
            line += f" That's inside the {money(r['buffer'])} buffer, so no penalty yet. Don't add more."
    elif r["room"] == 0:
        line = f"{name}: you've used all your room. More opens on 1 January."
    else:
        line = f"{name}: you can contribute {money(r['room'])} today."
    if r["total_penalty"]:
        line += f" Penalties so far: {money(r['total_penalty'])} over {len(r['penalty_months'])} month(s)."
    return line


def table(r: dict) -> str:
    head = f"{'Year':<6}{'New room':>13}{'Room 1 Jan':>13}{'Put in':>13}{'Took out':>13}{'Room 31 Dec':>13}{'Over by':>12}"
    lines = [head, "-" * len(head)]
    for y in r["years"]:
        lines.append(
            f"{y['year']:<6}{money(y['new_room']):>13}{money(y['room_jan1']):>13}{money(y['contributions']):>13}"
            f"{money(y['withdrawals']):>13}{money(y['room_end']):>13}{money(y['excess_end']):>12}"
        )
    return "\n".join(lines)


def can_i(profile, events, account: str, amount: int, today: date) -> str:
    before = track(account, profile, events, today)
    if before is None:
        return f"You don't have a {NAMES[account]} set up in your profile."
    trial = events + [Event(today, account, "contribution", amount)]
    after = track(account, profile, trial, today)
    if after["excess"] == 0:
        return f"Yes. {money(amount)} fits; you'll have {money(after['room'])} of {NAMES[account]} room left."
    taxable = max(after["excess"] - after["buffer"], 0)
    msg = f"Careful: that puts you {money(after['excess'])} over your {NAMES[account]} room."
    if taxable:
        msg += f" The CRA would charge {money((taxable + 50) // 100)} a month. The most you can add today is {money(before['room'] + max(before['buffer'] - before['excess'], 0) if account == 'rrsp' else before['room'])}."
    else:
        msg += " That's within the $2,000 RRSP buffer, so no penalty, but you can't deduct it yet."
    return msg


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="roomcheck", description="Track TFSA, RRSP and FHSA contribution room.")
    ap.add_argument("profile", help="your profile, a .toml file (see examples/profile.toml)")
    ap.add_argument("transactions", help="CSV with columns date,account,type,amount")
    ap.add_argument("--as-of", type=date.fromisoformat, default=date.today(), help="YYYY-MM-DD, default today")
    ap.add_argument("--account", choices=ACCOUNTS, help="only show this account")
    ap.add_argument("--can-i", nargs=2, metavar=("ACCOUNT", "AMOUNT"), help="check a contribution before you make it")
    args = ap.parse_args(argv)

    try:
        profile = load_profile(args.profile)
        events = load_events(args.transactions)
    except (OSError, ValueError) as exc:
        print(f"roomcheck: {exc}", file=sys.stderr)
        return 2

    if args.can_i:
        account = args.can_i[0].lower()
        if account not in ACCOUNTS:
            print(f"roomcheck: account must be one of {', '.join(ACCOUNTS)}", file=sys.stderr)
            return 2
        print(can_i(profile, events, account, to_cents(args.can_i[1]), args.as_of))
        return 0

    results = track_all(profile, events, args.as_of)
    if args.account:
        results = {k: v for k, v in results.items() if k == args.account}
    for r in results.values():
        print(summary(r))
    for r in results.values():
        print(f"\n{NAMES[r['account']]}\n{table(r)}")
        for m in r["penalty_months"]:
            print(f"  {m['month']}: highest excess {money(m['excess'])}, penalty {money(m['penalty'])}")
        for w in r["warnings"]:
            print(f"  note: {w}")
    return 0
