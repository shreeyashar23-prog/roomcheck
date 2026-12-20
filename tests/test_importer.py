from datetime import date
from pathlib import Path

import pytest

from roomcheck.importer import account_from_text, import_csv, parse_date, to_roomcheck_csv

IMPORTS = Path(__file__).parent.parent / "examples" / "imports"


def test_brokerage_export_keeps_only_contributions_and_withdrawals():
    r = import_csv((IMPORTS / "brokerage-activity.csv").read_text())
    assert to_roomcheck_csv(r["events"]).splitlines() == [
        "date,account,type,amount",
        "2025-01-06,tfsa,contribution,7000.00",
        "2025-03-10,tfsa,withdrawal,15000.00",
        "2025-10-01,tfsa,contribution,15000.00",
        "2026-02-01,rrsp,contribution,5000.00",
    ]
    assert [(s["line"], s["reason"].split(" ")[0]) for s in r["skipped"]] == [
        (3, "trade"), (4, "dividend"), (8, "fee"), (9, "transfer")]
    assert r["columns"]["date"] == "Transaction Date"
    assert r["columns"]["account"] == "Account Type"


def test_bank_statement_with_debit_and_credit_columns():
    # Only the first row says FHSA, so the rest need a default account.
    assert len(import_csv((IMPORTS / "bank-statement.csv").read_text())["events"]) == 1
    r = import_csv((IMPORTS / "bank-statement.csv").read_text(), "fhsa")
    assert [(e.date, e.account, e.kind, e.amount) for e in r["events"]] == [
        (date(2026, 2, 14), "fhsa", "contribution", 1_000_000),
        (date(2026, 6, 3), "fhsa", "contribution", 50_000),
        (date(2026, 11, 30), "fhsa", "withdrawal", 25_000),
    ]


def test_rows_with_no_account_need_a_default():
    text = "Date,Description,Amount\n2026-01-05,Contribution,500\n"
    r = import_csv(text)
    assert r["events"] == [] and "pick a default" in r["skipped"][0]["reason"]
    r = import_csv(text, "tfsa")
    assert r["events"][0].account == "tfsa"


def test_no_description_falls_back_to_sign():
    r = import_csv("Date,Amount\n2026-01-05,500\n2026-02-05,-200\n", "rrsp")
    assert [(e.kind, e.amount) for e in r["events"]] == [("contribution", 50000), ("withdrawal", 20000)]


def test_day_first_dates_are_detected_from_the_column():
    r = import_csv("Date,Type,Amount\n03/04/2026,Deposit,10\n25/04/2026,Deposit,10\n", "tfsa")
    assert [e.date for e in r["events"]] == [date(2026, 4, 3), date(2026, 4, 25)]


@pytest.mark.parametrize("text,want", [
    ("2026-01-05", date(2026, 1, 5)), ("2026/1/5", date(2026, 1, 5)), ("1/5/2026", date(2026, 1, 5)),
    ("05-Jan-2026", date(2026, 1, 5)), ("5 January 2026", date(2026, 1, 5)), ("Jan 5, 2026", date(2026, 1, 5)),
    ("Sept. 30 2026", date(2026, 9, 30)), ("2026-01-05T10:00:00Z", date(2026, 1, 5)),
])
def test_parse_date(text, want):
    assert parse_date(text) == want


def test_parse_date_rejects_nonsense():
    for bad in ["13/45/2026", "yesterday", ""]:
        with pytest.raises(ValueError):
            parse_date(bad)


@pytest.mark.parametrize("text,acct", [("Individual TFSA", "tfsa"), ("Self-directed RRSP", "rrsp"),
                                       ("First Home Savings", "fhsa"), ("Spousal RSP", "rrsp"),
                                       ("CELI", "tfsa"), ("Cash", None)])
def test_account_from_text(text, acct):
    assert account_from_text(text) == acct


def test_missing_columns_are_explained():
    with pytest.raises(ValueError, match="date column"):
        import_csv("When,Amount\nx,1\n")
    with pytest.raises(ValueError, match="amount column"):
        import_csv("Date,Note\n2026-01-01,x\n")
