"""Annual limits published by the Canada Revenue Agency.

Source: canada.ca, "MP, DB, RRSP, DPSP, ALDA, TFSA limits, YMPE and the YAMPE"
(checked 19 Dec 2026). Amounts are whole dollars.
"""

# TFSA dollar limit by calendar year. TFSAs started in 2009.
TFSA_LIMITS = {
    2009: 5000, 2010: 5000, 2011: 5000, 2012: 5000,
    2013: 5500, 2014: 5500, 2015: 10000,
    2016: 5500, 2017: 5500, 2018: 5500,
    2019: 6000, 2020: 6000, 2021: 6000, 2022: 6000,
    2023: 6500, 2024: 7000, 2025: 7000, 2026: 7000,
    2027: 7500,
}
TFSA_FIRST_YEAR = 2009

# RRSP dollar limit by tax year (the cap on the 18%-of-earned-income room).
RRSP_LIMITS = {
    2009: 21000, 2010: 22000, 2011: 22450, 2012: 22970, 2013: 23820,
    2014: 24270, 2015: 24930, 2016: 25370, 2017: 26010, 2018: 26230,
    2019: 26500, 2020: 27230, 2021: 27830, 2022: 29210, 2023: 30780,
    2024: 31560, 2025: 32490, 2026: 33810, 2027: 35390, 2028: 36390,
}
RRSP_RATE = 0.18
RRSP_BUFFER = 2000  # over-contributions up to this are not penalised

# First Home Savings Account (launched 1 April 2023).
FHSA_FIRST_YEAR = 2023
FHSA_ANNUAL = 8000
FHSA_CARRY_MAX = 8000
FHSA_LIFETIME = 40000

PENALTY_RATE = 0.01  # per month, on the highest excess in that month


def tfsa_limit(year: int) -> int:
    if year < TFSA_FIRST_YEAR:
        return 0
    if year in TFSA_LIMITS:
        return TFSA_LIMITS[year]
    # Not announced yet: assume the latest known limit.
    return TFSA_LIMITS[max(TFSA_LIMITS)]


def rrsp_limit(year: int) -> int:
    if year in RRSP_LIMITS:
        return RRSP_LIMITS[year]
    if year < min(RRSP_LIMITS):
        return RRSP_LIMITS[min(RRSP_LIMITS)]
    return RRSP_LIMITS[max(RRSP_LIMITS)]
