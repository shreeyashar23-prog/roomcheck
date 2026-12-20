"""The web page does its maths in JavaScript (docs/roomcheck.js). This runs it
under Node on a few hundred random histories and checks every number against
the Python engine."""
import json
import random
import shutil
import subprocess
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path

import pytest

from roomcheck import limits
from roomcheck.engine import ACCOUNTS, Event, Profile, track_all, what_if
from roomcheck.io import to_cents

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
HERE = Path(__file__).parent


def random_case(rng: random.Random):
    birth = rng.randint(1955, 2008)
    p = Profile(
        birth_year=birth,
        resident_since=rng.choice([None, None, rng.randint(2005, 2024)]),
        nonresident_years=rng.sample(range(2009, 2027), k=rng.choice([0, 0, 1, 2])),
        tfsa_opening=rng.choice([None, (rng.randint(2015, 2026), rng.randint(0, 9_000_000))]),
        rrsp_opening=rng.choice([None, (rng.randint(2018, 2026), rng.randint(0, 6_000_000))]),
        earned_income={y: rng.randint(0, 25_000_000) for y in range(2015, 2027) if rng.random() < 0.7},
        pension_adjustment={y: rng.randint(0, 800_000) for y in range(2015, 2027) if rng.random() < 0.2},
        fhsa_opened=rng.choice([None, rng.randint(2023, 2026)]),
    )
    events = []
    for _ in range(rng.randint(0, 40)):
        d = date(2009, 1, 1) + timedelta(days=rng.randint(0, 18 * 365 + 200))
        events.append(Event(d, rng.choice(ACCOUNTS), rng.choice(["contribution", "contribution", "withdrawal"]),
                            rng.randint(1, 2_500_000)))
    as_of = date(2015, 1, 1) + timedelta(days=rng.randint(0, 13 * 365))
    plan = [Event(as_of + timedelta(days=rng.randint(1, 500)), rng.choice(ACCOUNTS),
                  rng.choice(["contribution", "contribution", "withdrawal"]), rng.randint(1, 1_500_000))
            for _ in range(rng.randint(0, 5))]
    return p, events, as_of, plan


def ev_js(events):
    return [{"date": e.date.isoformat(), "account": e.account, "kind": e.kind, "amount": e.amount} for e in events]


def to_js(p, events, as_of, plan):
    d = asdict(p)
    return {
        "profile": d,
        "events": ev_js(events),
        "plan": ev_js(plan),
        "as_of": as_of.isoformat(),
    }


def test_js_matches_python():
    rng = random.Random(2026)
    cases = [random_case(rng) for _ in range(300)]
    amounts = ["1,234.50", "$7000", "0.005", "12", "99.994", "3.5"]
    payload = {"cases": [to_js(*c) for c in cases], "amounts": amounts}
    proc = subprocess.run([NODE, str(HERE / "js_parity.js")], input=json.dumps(payload),
                          capture_output=True, text=True, check=True)
    js = json.loads(proc.stdout)

    assert js["cents"] == [to_cents(a) for a in amounts]
    assert {int(k): v for k, v in js["limits"]["tfsa"].items()} == limits.TFSA_LIMITS
    assert {int(k): v for k, v in js["limits"]["rrsp"].items()} == limits.RRSP_LIMITS

    for (p, events, as_of, plan), got, got_wi in zip(cases, js["results"], js["whatifs"]):
        want = json.loads(json.dumps(track_all(p, events, as_of)))
        assert got == want, (p, as_of)
        want_wi = json.loads(json.dumps([what_if(a, p, events, plan, as_of) for a in ACCOUNTS]))
        assert got_wi == want_wi, (p, as_of, plan)


IMPORT_CASES = [
    ((Path(__file__).parent.parent / "examples/imports/brokerage-activity.csv").read_text(), None),
    ((Path(__file__).parent.parent / "examples/imports/bank-statement.csv").read_text(), "fhsa"),
    ("\ufeffDate,Description,Amount\r\n2026-01-05,Contribution,\"1,500.50\"\r\n05-Feb-2026,Withdrawal,(200)\r\n"
     "Mar 3, 2026,Dividend,4.10\r\n2026-04-01,Transfer in,900\r\nbad,Deposit,1\r\n2026-05-01,Deposit,\r\n", "tfsa"),
    ("Posting_Date,Plan Type,Debit,Credit\n31/01/2026,RRSP,,250\n02/02/2026,RRSP,100,\n03/02/2026,Cash,,9\n", None),
    ("Date,Amount\n2026-01-05,500\n2026-02-05,-200\n2026-03-05,0\n", "rrsp"),
]


def test_js_importer_matches_python():
    from roomcheck.importer import import_csv, to_roomcheck_csv
    payload = {"imports": [[t, a] for t, a in IMPORT_CASES]}
    proc = subprocess.run([NODE, str(HERE / "js_parity.js")], input=json.dumps(payload),
                          capture_output=True, text=True, check=True)
    js = json.loads(proc.stdout)["imports"]
    for (text, acct), got in zip(IMPORT_CASES, js):
        want = import_csv(text, acct)
        assert got["csv"] == to_roomcheck_csv(want["events"])
        assert got["skipped"] == want["skipped"]
        assert got["columns"] == want["columns"]
