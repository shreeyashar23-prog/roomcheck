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
