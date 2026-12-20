from pathlib import Path

import pytest

from roomcheck.cli import main, money
from roomcheck.io import parse_events, profile_from_dict, to_cents

EXAMPLES = Path(__file__).parent.parent / "examples"


@pytest.mark.parametrize("text,cents", [("1,234.50", 123450), ("$7000", 700000), ("0.005", 1), (12, 1200)])
def test_to_cents(text, cents):
    assert to_cents(text) == cents


def test_parse_events_accepts_aliases_and_skips_blank_rows():
    rows = [
        {"Date": "2026-01-02", "Account": "TFSA", "Type": "deposit", "Amount": "$1,000"},
        {"Date": "", "Account": "", "Type": "", "Amount": ""},
        {"Date": "2026-02-02", "Account": "rrsp", "Type": "W", "Amount": "50.25"},
    ]
    evs = parse_events(rows)
    assert [(e.account, e.kind, e.amount) for e in evs] == [("tfsa", "contribution", 100000), ("rrsp", "withdrawal", 5025)]


def test_parse_events_reports_line_number():
    with pytest.raises(ValueError, match="line 3"):
        parse_events([{"date": "2026-01-01", "account": "tfsa", "type": "c", "amount": "1"},
                      {"date": "nope", "account": "tfsa", "type": "c", "amount": "1"}])


def test_profile_from_dict():
    p = profile_from_dict({"birth_year": 1998, "rrsp": {"opening_year": 2026, "opening_room": 9200,
                                                        "earned_income": {"2026": 68000}},
                           "fhsa": {"opened": 2024}})
    assert p.rrsp_opening == (2026, 920000)
    assert p.earned_income == {2026: 6800000}
    assert p.fhsa_opened == 2024
    assert p.tfsa_opening is None


def test_money():
    assert money(123456) == "$1,234.56"
    assert money(-5) == "-$0.05"


def test_cli_example_runs(capsys):
    assert main([str(EXAMPLES / "profile.toml"), str(EXAMPLES / "transactions.csv"), "--as-of", "2026-12-20"]) == 0
    out = capsys.readouterr().out
    assert "TFSA: you can contribute $12,500.00 today. Penalties so far: $75.00 over 3 month(s)." in out
    assert "RRSP: you're over by $2,300.00" in out


def test_cli_can_i(capsys):
    args = [str(EXAMPLES / "profile.toml"), str(EXAMPLES / "transactions.csv"), "--as-of", "2026-12-20"]
    main(args + ["--can-i", "tfsa", "5000"])
    assert capsys.readouterr().out.startswith("Yes. $5,000.00 fits")
    main(args + ["--can-i", "tfsa", "15000"])
    assert "$2,500.00 over" in capsys.readouterr().out


def test_cli_bad_file(capsys, tmp_path):
    bad = tmp_path / "t.csv"
    bad.write_text("date,account,type,amount\n2026-01-01,lira,c,5\n")
    assert main([str(EXAMPLES / "profile.toml"), str(bad)]) == 2
    assert "unknown account" in capsys.readouterr().err


def test_cli_advice_and_plan(capsys):
    args = [str(EXAMPLES / "profile.toml"), str(EXAMPLES / "transactions.csv"), "--as-of", "2026-12-20"]
    main(args)
    out = capsys.readouterr().out
    assert "To stop the penalty, withdraw $300.00 now." in out
    assert "On 1 January 2027 you'll have $20,000.00 of room." in out
    main(args + ["--plan", str(EXAMPLES / "plan.csv")])
    out = capsys.readouterr().out
    assert "2026-12-28  put in   $10,000.00  -> ok, $2,500.00 room left" in out
    assert "OVER by $2,500.00, $25.00/month penalty. Only $2,500.00 fits that day." in out


def test_cli_import(capsys, tmp_path):
    out = tmp_path / "history.csv"
    assert main(["import", str(EXAMPLES / "imports" / "bank-statement.csv"), "--account", "fhsa", "-o", str(out)]) == 0
    assert out.read_text().splitlines()[1] == "2026-02-14,fhsa,contribution,10000.00"
    printed = capsys.readouterr().out
    assert "Found 3 contribution(s)/withdrawal(s); skipped 1 row(s)." in printed
    assert "line 3: skipped, interest" in printed
    # the imported file works as a history
    assert main([str(EXAMPLES / "profile.toml"), str(out), "--as-of", "2026-12-20", "--account", "fhsa"]) == 0
