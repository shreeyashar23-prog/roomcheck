from datetime import date

import pytest

from roomcheck.engine import Event, Profile, track

D = 100  # cents per dollar


def ev(d, account, kind, dollars):
    return Event(date.fromisoformat(d), account, kind, dollars * D)


def c(d, dollars, account="tfsa"):
    return ev(d, account, "contribution", dollars)


def w(d, dollars, account="tfsa"):
    return ev(d, account, "withdrawal", dollars)


ADULT_2009 = Profile(birth_year=1980)


# ------------------------------------------------------------------ TFSA

def test_tfsa_cumulative_room_matches_cra_totals():
    # CRA: someone eligible since 2009 who never contributed has $109,000 in 2026
    r = track("tfsa", ADULT_2009, [], date(2026, 6, 1))
    assert r["room"] == 109_000 * D
    r = track("tfsa", ADULT_2009, [], date(2027, 1, 1))
    assert r["room"] == 116_500 * D


def test_tfsa_room_starts_the_year_you_turn_18():
    p = Profile(birth_year=2005)  # turns 18 in 2023
    r = track("tfsa", p, [], date(2026, 6, 1))
    assert r["years"][0]["year"] == 2023
    assert r["room"] == (6500 + 7000 + 7000 + 7000) * D


def test_tfsa_room_starts_when_you_become_resident_and_skips_years_abroad():
    p = Profile(birth_year=1990, resident_since=2020, nonresident_years=[2022])
    r = track("tfsa", p, [], date(2024, 6, 1))
    assert r["room"] == (6000 + 6000 + 6500 + 7000) * D


def test_withdrawal_comes_back_next_january_not_now():
    p = Profile(birth_year=1980, tfsa_opening=(2025, 7000 * D))
    events = [c("2025-02-01", 7000), w("2025-06-01", 5000)]
    mid = track("tfsa", p, events, date(2025, 12, 31))
    assert mid["room"] == 0
    nxt = track("tfsa", p, events, date(2026, 1, 1))
    assert nxt["room"] == (5000 + 7000) * D


def test_withdraw_and_recontribute_same_year_is_an_over_contribution():
    p = Profile(birth_year=1980, tfsa_opening=(2025, 0))
    events = [w("2025-03-10", 15000), c("2025-10-01", 15000)]
    r = track("tfsa", p, events, date(2025, 12, 31))
    assert r["excess"] == 15000 * D
    assert [m["month"] for m in r["penalty_months"]] == ["2025-10", "2025-11", "2025-12"]
    assert r["total_penalty"] == 3 * 150 * D


def test_excess_is_cleared_on_january_1_and_january_is_not_penalised():
    p = Profile(birth_year=1980, tfsa_opening=(2025, 1000 * D))
    events = [c("2025-12-15", 3000)]
    r = track("tfsa", p, events, date(2026, 2, 1))
    assert [m["month"] for m in r["penalty_months"]] == ["2025-12"]
    assert r["excess"] == 0
    assert r["room"] == (7000 - 2000) * D


def test_a_few_days_over_still_costs_the_whole_month():
    p = Profile(birth_year=1980, tfsa_opening=(2025, 5000 * D))
    events = [c("2025-04-28", 6000), w("2025-04-30", 1000)]
    r = track("tfsa", p, events, date(2025, 5, 31))
    assert r["penalty_months"] == [{"month": "2025-04", "excess": 1000 * D, "penalty": 10 * D}]
    assert r["excess"] == 0


def test_withdrawal_that_fixes_an_excess_is_not_added_back_twice():
    # CRA example: over by 2,000, withdraw 2,000 to fix it. Next year you get the
    # normal limit, not the limit plus the 2,000.
    p = Profile(birth_year=1980, tfsa_opening=(2025, 7000 * D))
    events = [c("2025-02-01", 9000), w("2025-03-01", 2000)]
    r = track("tfsa", p, events, date(2026, 1, 2))
    assert r["room"] == 7000 * D


def test_partly_qualifying_withdrawal():
    # over by 1,000, then withdraw 4,000: 1,000 fixes the excess, 3,000 comes back next year
    p = Profile(birth_year=1980, tfsa_opening=(2025, 5000 * D))
    events = [c("2025-02-01", 6000), w("2025-05-01", 4000)]
    r = track("tfsa", p, events, date(2026, 1, 2))
    assert r["room"] == (3000 + 7000) * D


def test_excess_left_at_year_end_eats_next_years_room():
    p = Profile(birth_year=1980, tfsa_opening=(2025, 0))
    events = [c("2025-11-01", 10000)]
    r = track("tfsa", p, events, date(2026, 3, 1))
    assert r["excess"] == 3000 * D
    assert r["room"] == 0
    assert [m["month"] for m in r["penalty_months"]] == ["2025-11", "2025-12", "2026-01", "2026-02", "2026-03"]


def test_opening_room_ignores_older_transactions_with_a_note():
    p = Profile(birth_year=1980, tfsa_opening=(2026, 4000 * D))
    r = track("tfsa", p, [c("2020-01-01", 1000)], date(2026, 6, 1))
    assert r["room"] == 4000 * D
    assert "ignored" in r["warnings"][0]


def test_contribution_while_nonresident_is_flagged():
    p = Profile(birth_year=1980, nonresident_years=[2024])
    r = track("tfsa", p, [c("2024-05-01", 100)], date(2024, 6, 1))
    assert any("non-resident" in x for x in r["warnings"])


# ------------------------------------------------------------------ RRSP

def test_rrsp_new_room_is_18_percent_of_last_years_income_capped():
    p = Profile(birth_year=1980, earned_income={2024: 50_000 * D, 2025: 500_000 * D})
    r = track("rrsp", p, [], date(2026, 6, 1))
    assert [y["new_room"] for y in r["years"]] == [9000 * D, 33_810 * D]
    assert r["room"] == (9000 + 33_810) * D


def test_rrsp_pension_adjustment_reduces_room():
    p = Profile(birth_year=1980, earned_income={2025: 80_000 * D}, pension_adjustment={2025: 6000 * D})
    r = track("rrsp", p, [], date(2026, 6, 1))
    assert r["room"] == (14_400 - 6000) * D


def test_rrsp_opening_from_notice_of_assessment():
    p = Profile(birth_year=1980, rrsp_opening=(2026, 9200 * D), earned_income={2026: 70_000 * D})
    r = track("rrsp", p, [c("2026-03-01", 5000, "rrsp")], date(2027, 2, 1))
    assert r["room"] == (4200 + 12_600) * D


def test_rrsp_2000_buffer_before_penalty():
    p = Profile(birth_year=1980, rrsp_opening=(2026, 1000 * D))
    r = track("rrsp", p, [c("2026-03-01", 3000, "rrsp")], date(2026, 4, 30))
    assert r["excess"] == 2000 * D
    assert r["penalty_months"] == []
    r = track("rrsp", p, [c("2026-03-01", 3500, "rrsp")], date(2026, 4, 30))
    assert r["total_penalty"] == 2 * 5 * D  # 1% of the 500 above the buffer, two months


def test_rrsp_withdrawal_does_not_restore_room_but_clears_excess():
    p = Profile(birth_year=1980, rrsp_opening=(2026, 5000 * D))
    r = track("rrsp", p, [c("2026-02-01", 5000, "rrsp"), w("2026-06-01", 3000, "rrsp")], date(2026, 12, 1))
    assert r["room"] == 0
    p2 = Profile(birth_year=1980, rrsp_opening=(2026, 1000 * D))
    r2 = track("rrsp", p2, [c("2026-02-01", 5000, "rrsp"), w("2026-06-01", 3000, "rrsp")], date(2026, 12, 1))
    assert r2["excess"] == 1000 * D


def test_no_rrsp_info_means_no_rrsp_report():
    assert track("rrsp", Profile(birth_year=1980), [], date(2026, 1, 1)) is None


# ------------------------------------------------------------------ FHSA

def test_fhsa_carries_forward_at_most_8000():
    p = Profile(birth_year=1995, fhsa_opened=2023)
    r = track("fhsa", p, [], date(2025, 6, 1))
    assert [y["room_jan1"] for y in r["years"]] == [8000 * D, 16_000 * D, 16_000 * D]


def test_fhsa_partial_carry_forward():
    p = Profile(birth_year=1995, fhsa_opened=2024)
    r = track("fhsa", p, [c("2024-06-01", 5000, "fhsa")], date(2025, 6, 1))
    assert r["room"] == (3000 + 8000) * D


def test_fhsa_lifetime_limit_40000():
    p = Profile(birth_year=1995, fhsa_opened=2023)
    events = [c(f"{y}-02-01", 8000, "fhsa") for y in range(2023, 2028)]
    r = track("fhsa", p, events, date(2028, 6, 1))
    assert r["room"] == 0
    assert r["years"][-1]["new_room"] == 0
    assert r["excess"] == 0


def test_fhsa_over_contribution_penalty():
    p = Profile(birth_year=1995, fhsa_opened=2026)
    r = track("fhsa", p, [c("2026-02-01", 9000, "fhsa")], date(2026, 3, 31))
    assert r["total_penalty"] == 2 * 10 * D


def test_no_fhsa_means_no_report():
    assert track("fhsa", Profile(birth_year=1995), [], date(2026, 1, 1)) is None


# ------------------------------------------------------------------ misc

def test_future_transactions_are_ignored():
    p = Profile(birth_year=1980, tfsa_opening=(2026, 7000 * D))
    r = track("tfsa", p, [c("2026-12-31", 7000)], date(2026, 6, 1))
    assert r["room"] == 7000 * D


@pytest.mark.parametrize("bad", [
    dict(account="lira", kind="contribution", amount=1),
    dict(account="tfsa", kind="gift", amount=1),
    dict(account="tfsa", kind="contribution", amount=0),
])
def test_event_validation(bad):
    with pytest.raises(ValueError):
        Event(date(2026, 1, 1), **bad)


# ------------------------------------------------------------- new outputs

from roomcheck.engine import what_if  # noqa: E402


def test_timeline_has_month_end_room_and_excess():
    p = Profile(birth_year=1980, tfsa_opening=(2025, 7000 * D))
    r = track("tfsa", p, [c("2025-03-05", 9000), w("2025-03-20", 2000)], date(2025, 4, 10))
    tl = {t["month"]: t for t in r["timeline"]}
    assert tl["2025-02"] == {"month": "2025-02", "room": 7000 * D, "excess": 0, "highest": 0}
    assert tl["2025-03"] == {"month": "2025-03", "room": 0, "excess": 0, "highest": 2000 * D}
    assert list(tl)[-1] == "2025-04"


def test_pending_addback_and_next_year_outlook():
    p = Profile(birth_year=1980, tfsa_opening=(2026, 0))
    r = track("tfsa", p, [w("2026-05-01", 4000)], date(2026, 12, 1))
    assert r["pending_addback"] == 4000 * D
    assert r["next_year"] == {"year": 2027, "room": (4000 + 7500) * D, "excess": 0}


def test_next_year_absorbs_excess():
    p = Profile(birth_year=1980, tfsa_opening=(2026, 0))
    r = track("tfsa", p, [c("2026-11-01", 9000)], date(2026, 12, 1))
    assert r["next_year"] == {"year": 2027, "room": 0, "excess": 1500 * D}


def test_what_if_flags_the_contribution_that_goes_over():
    p = Profile(birth_year=1980, tfsa_opening=(2026, 7000 * D))
    past = [w("2026-03-01", 5000)]
    plan = [c("2027-01-15", 9000), c("2026-12-30", 6000), c("2026-12-31", 2000)]
    out = what_if("tfsa", p, past, plan, date(2026, 12, 20))
    assert [(s["date"], s["ok"]) for s in out["steps"]] == [
        ("2026-12-30", True), ("2026-12-31", False), ("2027-01-15", True)]
    assert out["steps"][1]["excess_after"] == 1000 * D
    assert out["steps"][1]["monthly_penalty"] == 10 * D
    # On 1 Jan 2027: 7,500 new + 5,000 withdrawn - 1,000 excess = 11,500; then 9,000 in.
    assert out["steps"][2]["room_after"] == 2500 * D
    assert out["result"]["as_of"] == "2027-07-31"


def test_what_if_ignores_plans_in_the_past_and_other_accounts():
    p = Profile(birth_year=1980, tfsa_opening=(2026, 7000 * D))
    out = what_if("tfsa", p, [], [c("2026-01-01", 100), c("2026-12-25", 100, "rrsp")], date(2026, 12, 20))
    assert out["steps"] == []
