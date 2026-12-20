# RoomCheck

**Know your TFSA, RRSP and FHSA contribution room before the CRA tells you.**

**[Try it live](https://shreeyashar23-prog.github.io/roomcheck/)** · runs entirely in your browser, nothing is sent anywhere

![CI](https://github.com/shreeyashar23-prog/roomcheck/actions/workflows/ci.yml/badge.svg)

RoomCheck takes what you know (your birth year, the room on your CRA account or Notice of Assessment, and a list of what you put in and took out) and tells you, in one sentence per account, how much you can contribute today. If you've gone over, it tells you by how much, since when, what the CRA will charge, and the cheapest way out. Then it lets you try a contribution **before** you make it.

![RoomCheck demo](docs/demo.gif)

[Watch the demo video (MP4)](docs/demo.mp4)

It runs as a web page (everything stays in your browser) and as a Python command line tool. Both use the same rules, and the tests check that they agree to the cent.

## What makes it different

Most TFSA calculators ask for one number and subtract. RoomCheck replays your actual history the way the CRA does:

- **Month-by-month room chart.** See exactly when you were over and by how much, not just today's total. The CRA penalty is charged on the highest excess in each month, so the month view is the one that matters.
- **Plan ahead.** Enter contributions or withdrawals you're thinking about and it plays them forward, including the 1 January top-up, and marks each one as fine or as a penalty, with how much would have fit that day.
- **"Fix it" advice.** If you're over: how much to withdraw to stop the penalty, and what waiting for 1 January would cost instead. If you withdrew this year: when that room actually comes back.
- **TFSA, RRSP and FHSA together**, each with its own rules (the RRSP's $2,000 buffer, the FHSA's $8,000 carry-forward cap and $40,000 lifetime limit).
- **Import your real history.** Drop a bank or brokerage CSV export on the page and it keeps the contributions and withdrawals, skips trades, dividends and fees, and tells you why for every row it skipped.
- **Checked against the CRA.** The engine reproduces the CRA's published $109,000 TFSA total for 2026, and 300 random histories run through both the Python and browser engines to prove they agree to the cent.

## The mistake it catches

The most common TFSA penalty isn't putting in too much. It's taking money out and putting it back in the same year.

> In March you take $15,000 out of your TFSA for a car. In October you put the $15,000 back.
> You only had $12,500 of room, because withdrawals only come back as room **next January**.
> You were $2,500 over for three months. The CRA charges 1% a month: **$75**, plus a letter asking you to file form RC243.

RoomCheck shows exactly that:

```
$ roomcheck examples/profile.toml examples/transactions.csv --as-of 2026-12-20
TFSA: you can contribute $12,500.00 today. Penalties so far: $75.00 over 3 month(s).
  - On 1 January 2027 you'll have $20,000.00 of room.
RRSP: you're over by $2,300.00. That costs $3.00 a month until you withdraw it. Penalties so far: $6.00 over 2 month(s).
  - To stop the penalty, withdraw $300.00 now.
  - On 1 January 2027 you'll have $9,940.00 of room.
FHSA: you've used all your room. More opens on 1 January.
  - On 1 January 2027 you'll have $8,000.00 of room.
```

And before you contribute, you can try out a plan ([example](examples/plan.csv)):

```
$ roomcheck examples/profile.toml examples/transactions.csv --as-of 2026-12-20 --plan examples/plan.csv
TFSA plan:
  2026-12-28  put in   $10,000.00  -> ok, $2,500.00 room left
  2026-12-30  put in    $5,000.00  -> OVER by $2,500.00, $25.00/month penalty. Only $2,500.00 fits that day.
  2027-01-05  put in    $7,500.00  -> OVER by $2,500.00, $25.00/month penalty. Only $5,000.00 fits that day.
FHSA plan:
  2027-03-01  put in    $8,000.00  -> ok, $0.00 room left
```

The fix is obvious once you see it: put $2,500 in now and the rest after 1 January.

## Why I built this

TFSA, RRSP and FHSA room each follow different rules, and the CRA's own number in My Account can lag by months because it only updates after your bank reports. The penalties are small at first but quietly add up every month, and most people only find out when a letter arrives. I wanted a tool that works out the number from first principles, explains each step year by year, and that I could check line by line against the CRA's published rules.

## The rules

| | TFSA | RRSP | FHSA |
|---|---|---|---|
| New room | Annual limit every 1 Jan once you're 18 and a resident ($7,000 in 2026, $7,500 in 2027) | 18% of last year's earned income, up to the annual max ($33,810 for 2026, $35,390 for 2027), minus pension adjustment | $8,000 a year from the year you open it |
| Unused room | Carries forward forever | Carries forward forever | Up to $8,000 carries forward; $40,000 lifetime |
| Withdrawals | Added back as room next 1 January | Never added back | Never added back |
| Penalty | 1% a month on the highest excess that month | Same, but only on the part above $2,000 | 1% a month |

A few details that are easy to get wrong, and that the tests pin down:

- **The 1 January top-up happens first.** If you're over in December, the new year's room absorbs it and January isn't penalised.
- **A few days over still costs a whole month.** The penalty is on the *highest* excess in each calendar month.
- **A withdrawal that fixes an over-contribution isn't added back twice.** If you were $2,000 over and took $2,000 out, next year you get the normal limit, not the limit plus $2,000 (the "qualifying portion" rule).
- **Years abroad don't earn TFSA room**, and contributing while non-resident is flagged.

All limits are in [`roomcheck/limits.py`](roomcheck/limits.py), copied from the CRA's [published table](https://www.canada.ca/en/revenue-agency/services/tax/registered-plans-administrators/pspa/mp-rrsp-dpsp-tfsa-limits-ympe.html). A test checks that someone eligible since 2009 has exactly the CRA's figure of $109,000 of TFSA room in 2026.

## Use it

**In the browser:** use the [live page](https://shreeyashar23-prog.github.io/roomcheck/), or open [`docs/index.html`](docs/index.html) locally. There's nothing to install; it loads an example you can replace with your own numbers.

**On the command line** (Python 3.11+, no dependencies):

```bash
pip install -e .
roomcheck examples/profile.toml examples/transactions.csv
roomcheck my-profile.toml my-history.csv --account tfsa
roomcheck my-profile.toml my-history.csv --can-i rrsp 5000
roomcheck my-profile.toml my-history.csv --plan my-plan.csv
```

Your profile is a small TOML file ([example](examples/profile.toml)):

```toml
birth_year = 1998
resident_since = 2015

[tfsa]               # optional: "TFSA room available on January 1" from CRA My Account
opening_year = 2026
opening_room = 14500

[rrsp]               # "RRSP deduction limit" from your Notice of Assessment
opening_year = 2026
opening_room = 9200
[rrsp.earned_income]
2026 = 68000         # used to estimate next year's room

[fhsa]
opened = 2024
```

Your history is a CSV ([example](examples/transactions.csv)) with `date,account,type,amount`. `type` is `contribution` or `withdrawal` (`deposit`, `c` and `w` also work).

### Import from your bank or brokerage

You don't have to type your history. Download your account activity as a CSV and either drop it on the web page or convert it on the command line:

```
$ roomcheck import examples/imports/brokerage-activity.csv -o history.csv
Found 4 contribution(s)/withdrawal(s); skipped 4 row(s).
  line 3: skipped, trade
  line 4: skipped, dividend
  line 8: skipped, fee
  line 9: skipped, transfer between accounts or institutions (doesn't change room if it was a direct transfer; check by hand)
```

The importer finds the date, amount (or debit/credit), description and account columns by name, understands common date formats (`2026-01-05`, `01/05/2026`, `05-Jan-2026`, `Jan 5, 2026`), and works out the account from an account column or the description. Use `--account tfsa` for files that don't say. Transfers are flagged rather than counted, because a direct transfer between institutions doesn't use room but a withdrawal and re-deposit does. The two sample files in [`examples/imports/`](examples/imports/) are made-up layouts in the style of typical exports.

## How it works

### Architecture

```mermaid
flowchart LR
    A[Bank / brokerage<br/>CSV export] -->|importer| B[History<br/>date, account, type, amount]
    P[Profile<br/>birth year, NOA room, income] --> E
    B --> E[Engine<br/>one state machine per account]
    L[CRA limits<br/>by year] --> E
    E --> T[Monthly timeline<br/>room + highest excess]
    T --> R[Room today, penalties,<br/>fix-it advice, next 1 Jan]
    F[Planned transactions] -->|what-if| E
    R --> CLI[Python CLI]
    R --> WEB[Web page<br/>JS port of the engine]
```

The same engine exists twice: in Python (`roomcheck/`) for the command line and tests, and in plain JavaScript (`docs/roomcheck.js`) so the web page runs with no server and no data leaving the browser. A parity test keeps the two identical.

### The engine

Each account is a small state machine with two numbers: **room left** and **excess**.

1. **1 January:** the account gains that year's new room (TFSA limit, 18% of last year's income for an RRSP, $8,000 plus carry-forward for an FHSA). New room pays off any excess first, and for a TFSA, last year's withdrawals are added back here and only here.
2. **Contribution:** uses room first; anything beyond becomes excess.
3. **Withdrawal:** follows the account's rule. A TFSA withdrawal first reduces any excess (that "qualifying portion" is never added back), and the rest returns as room next January. RRSP and FHSA withdrawals never restore room.
4. **Timeline:** after every change the engine records `(date, excess, room)`. The penalty for each month is 1% of the *highest* excess that month (above the $2,000 buffer for an RRSP), which is how the CRA computes it, and why being over for three days still costs a full month.

`what_if()` is the same replay with your planned transactions added. It reports where you stand right after each step and plays forward six months past the last one, so the next 1 January is always visible.

### Design decisions

- **Integer cents everywhere.** Floats would make `0.1 + 0.2` errors show up as one-cent disagreements between Python and JavaScript. Every amount is an `int` of cents and rounding is explicitly half-up.
- **Replay, don't subtract.** Room depends on *when* things happened (withdrawals only return in January; excess is charged per month), so the engine replays the history in date order instead of summing totals.
- **Two engines, one truth.** Rather than trust a port by eye, `tests/test_js_parity.py` feeds 300 random histories and plans and a set of messy CSV exports through both and compares every field.
- **Explain what was skipped.** The importer never silently drops a row; every skipped line comes back with a reason (trade, dividend, fee, unclear transfer, no date).
- **No dependencies.** The Python package uses only the standard library and the page uses no framework, so there's nothing to install or audit.

### Code map

```
roomcheck/
  limits.py    CRA limits by year, from canada.ca
  engine.py    account state machines, monthly timeline, what_if()
  importer.py  bank/brokerage CSV export -> history
  io.py        TOML profile and CSV history reader
  cli.py       plain-English output, advice, plan and import commands
docs/
  roomcheck.js the engine and importer in JavaScript
  app.js       the page: results, SVG chart, planner, file import
  index.html   no frameworks, no tracking, no network calls
tests/         68 tests
  test_engine.py       the rules, one test per edge case
  test_importer.py     column detection, date formats, what gets skipped
  test_js_parity.py    Python and JavaScript compared to the cent
```

```bash
pip install -e ".[dev]"
pytest -q            # the JS parity tests run if Node.js is installed
```

## Not covered (yet)

Home Buyers' Plan and Lifelong Learning Plan repayments, RRSP-to-FHSA transfers, spousal RRSPs, the separate rules for RRSP over-contributions before age 18, and the 15-year FHSA closing date. RoomCheck is an estimate to help you avoid mistakes, not tax advice; the number in your CRA My Account is the official one.

## License

MIT
