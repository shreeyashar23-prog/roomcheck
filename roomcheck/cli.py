"""Command line: python -m roomcheck PROFILE.toml TRANSACTIONS.csv"""
from __future__ import annotations

import argparse
import sys
from datetime import date

from .engine import ACCOUNTS, Event, track, track_all, what_if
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


def advice(r: dict) -> list[str]:
    """Plain next steps: how to stop a penalty, and what changes on 1 January."""
    tips = []
    nxt = r["next_year"]
    taxable = max(r["excess"] - r["buffer"], 0)
    if taxable:
        monthly = (taxable + 50) // 100
        tip = f"To stop the penalty, withdraw {money(taxable)} now."
        if nxt["excess"] <= r["buffer"]:
            left = 12 - int(r["as_of"][5:7])
            if left:
                tip += f" If you wait for 1 January's new room instead, that's {left} more month(s), about {money(monthly * left)}."
        else:
            tip += f" New room on 1 January won't cover it, so it keeps costing {money(monthly)} a month."
        tips.append(tip)
    if r.get("pending_addback"):
        tips.append(f"The {money(r['pending_addback'])} you took out this year comes back as room on 1 January {nxt['year']}, not before.")
    if not r["excess"] or nxt["excess"] < r["excess"]:
        tips.append(f"On 1 January {nxt['year']} you'll have {money(nxt['room'])} of room" +
                    (f" (still {money(nxt['excess'])} over)." if nxt["excess"] else "."))
    return tips


def plan_report(out: dict) -> str:
    name = NAMES[out["result"]["account"]]
    lines = [f"{name} plan:"]
    for s in out["steps"]:
        verb = "put in" if s["kind"] == "contribution" else "take out"
        if s["ok"]:
            state = f"ok, {money(s['room_after'])} room left" if not s["excess_after"] else \
                f"ok, {money(s['excess_after'])} over but inside the buffer"
        else:
            state = (f"OVER by {money(s['excess_after'])}, {money(s['monthly_penalty'])}/month penalty. "
                     f"Only {money(s['room_before'])} fits that day.")
        lines.append(f"  {s['date']}  {verb} {money(s['amount']):>12}  -> {state}")
    if len(lines) == 1:
        lines.append("  (no future transactions for this account)")
    return "\n".join(lines)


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


def import_main(argv) -> int:
    from .importer import import_csv, to_roomcheck_csv

    ap = argparse.ArgumentParser(prog="roomcheck import",
                                 description="Turn a bank or brokerage CSV export into a RoomCheck history file.")
    ap.add_argument("export", help="the CSV you downloaded")
    ap.add_argument("--account", choices=ACCOUNTS, help="use this account when a row doesn't say")
    ap.add_argument("-o", "--out", help="write the history here (default: print it)")
    args = ap.parse_args(argv)
    try:
        with open(args.export, encoding="utf-8-sig", errors="replace") as f:
            result = import_csv(f.read(), args.account)
    except (OSError, ValueError) as exc:
        print(f"roomcheck: {exc}", file=sys.stderr)
        return 2
    text = to_roomcheck_csv(result["events"])
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        sys.stdout.write(text)
    report = sys.stderr if not args.out else sys.stdout
    print(f"Found {len(result['events'])} contribution(s)/withdrawal(s); skipped {len(result['skipped'])} row(s).", file=report)
    for sk in result["skipped"]:
        print(f"  line {sk['line']}: skipped, {sk['reason']}", file=report)
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "import":
        return import_main(argv[1:])
    ap = argparse.ArgumentParser(prog="roomcheck", description="Track TFSA, RRSP and FHSA contribution room. "
                                 "Use 'roomcheck import EXPORT.csv' to convert a bank or brokerage export first.")
    ap.add_argument("profile", help="your profile, a .toml file (see examples/profile.toml)")
    ap.add_argument("transactions", help="CSV with columns date,account,type,amount")
    ap.add_argument("--as-of", type=date.fromisoformat, default=date.today(), help="YYYY-MM-DD, default today")
    ap.add_argument("--account", choices=ACCOUNTS, help="only show this account")
    ap.add_argument("--can-i", nargs=2, metavar=("ACCOUNT", "AMOUNT"), help="check a contribution before you make it")
    ap.add_argument("--plan", metavar="CSV", help="future transactions to try out (same columns as your history)")
    args = ap.parse_args(argv)

    try:
        profile = load_profile(args.profile)
        events = load_events(args.transactions)
        plan = load_events(args.plan) if args.plan else None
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

    if plan is not None:
        accounts = [args.account] if args.account else sorted({e.account for e in plan}, key=ACCOUNTS.index)
        for a in accounts:
            out = what_if(a, profile, events, plan, args.as_of)
            print(plan_report(out) if out else f"No {NAMES[a]} set up in your profile.")
        return 0

    results = track_all(profile, events, args.as_of)
    if args.account:
        results = {k: v for k, v in results.items() if k == args.account}
    for r in results.values():
        print(summary(r))
        for tip in advice(r):
            print(f"  - {tip}")
    for r in results.values():
        print(f"\n{NAMES[r['account']]}\n{table(r)}")
        for m in r["penalty_months"]:
            print(f"  {m['month']}: highest excess {money(m['excess'])}, penalty {money(m['penalty'])}")
        for w in r["warnings"]:
            print(f"  note: {w}")
    return 0
