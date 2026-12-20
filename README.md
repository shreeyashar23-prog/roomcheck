# RoomCheck

**Know your TFSA, RRSP and FHSA contribution room before the CRA tells you.**

**[Try it live](https://shreeyashar23-prog.github.io/roomcheck/)** · runs entirely in your browser, nothing is sent anywhere

![CI](https://github.com/shreeyashar23-prog/roomcheck/actions/workflows/ci.yml/badge.svg)

RoomCheck takes what you know (your birth year, the room on your CRA account or Notice of Assessment, and a list of what you put in and took out) and tells you, in one sentence per account, how much you can contribute today. If you've gone over, it tells you by how much, since when, and roughly what the CRA will charge.

![RoomCheck results](docs/screenshot.png)

It runs as a web page (everything stays in your browser) and as a Python command line tool. Both use the same rules, and the tests check that they agree to the cent.

## The mistake it catches

The most common TFSA penalty isn't putting in too much. It's taking money out and putting it back in the same year.

> In March you take $15,000 out of your TFSA for a car. In October you put the $15,000 back.
> You only had $12,500 of room, because withdrawals only come back as room **next January**.
> You were $2,500 over for three months. The CRA charges 1% a month: **$75**, plus a letter asking you to file form RC243.

RoomCheck shows exactly that:

```
$ roomcheck examples/profile.toml examples/transactions.csv --as-of 2026-12-20
TFSA: you can contribute $12,500.00 today. Penalties so far: $75.00 over 3 month(s).
RRSP: you're over by $2,300.00. That costs $3.00 a month until you withdraw it. Penalties so far: $6.00 over 2 month(s).
FHSA: you've used all your room. More opens on 1 January.
```

And before you contribute, you can ask:

```
$ roomcheck examples/profile.toml examples/transactions.csv --can-i tfsa 15000
Careful: that puts you $2,500.00 over your TFSA room. The CRA would charge $25.00 a month. The most you can add today is $12,500.00.
```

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

## How it works

```
roomcheck/
  limits.py    CRA limits by year
  engine.py    one small state machine per account + a monthly penalty timeline
  io.py        TOML profile and CSV reader
  cli.py       plain-English output
docs/
  roomcheck.js the same engine in JavaScript, for the web page
  index.html   the page (no frameworks, no tracking, no network calls)
tests/
  test_engine.py       the rules, one test per edge case
  test_js_parity.py    300 random histories through both engines, compared to the cent
```

Each account keeps two numbers: **room left** and **excess**. On 1 January it gains the year's new room, which first pays off any excess. A contribution uses room first; anything beyond becomes excess. Withdrawals follow each account's own rule. Every change is recorded on a timeline, and the penalty for each month is 1% of the highest excess on that timeline during the month. All money is in integer cents so Python and JavaScript round identically.

```bash
pip install -e ".[dev]"
pytest -q            # the JS parity test runs if Node.js is installed
```

## Not covered (yet)

Home Buyers' Plan and Lifelong Learning Plan repayments, RRSP-to-FHSA transfers, spousal RRSPs, the separate rules for RRSP over-contributions before age 18, and the 15-year FHSA closing date. RoomCheck is an estimate to help you avoid mistakes, not tax advice; the number in your CRA My Account is the official one.

## License

MIT
