// RoomCheck engine for the browser. A line-for-line port of roomcheck/engine.py;
// tests/test_js_parity.py runs both on the same inputs and checks they agree.
// Money is integer cents. Dates are "YYYY-MM-DD" strings.
(function (root) {
  "use strict";

  const TFSA_LIMITS = {
    2009: 5000, 2010: 5000, 2011: 5000, 2012: 5000,
    2013: 5500, 2014: 5500, 2015: 10000,
    2016: 5500, 2017: 5500, 2018: 5500,
    2019: 6000, 2020: 6000, 2021: 6000, 2022: 6000,
    2023: 6500, 2024: 7000, 2025: 7000, 2026: 7000,
    2027: 7500,
  };
  const RRSP_LIMITS = {
    2009: 21000, 2010: 22000, 2011: 22450, 2012: 22970, 2013: 23820,
    2014: 24270, 2015: 24930, 2016: 25370, 2017: 26010, 2018: 26230,
    2019: 26500, 2020: 27230, 2021: 27830, 2022: 29210, 2023: 30780,
    2024: 31560, 2025: 32490, 2026: 33810, 2027: 35390, 2028: 36390,
  };
  const TFSA_FIRST_YEAR = 2009;
  const RRSP_BUFFER = 2000;
  const FHSA_ANNUAL = 8000, FHSA_CARRY_MAX = 8000, FHSA_LIFETIME = 40000;
  const ACCOUNTS = ["tfsa", "rrsp", "fhsa"];

  const years = (o) => Object.keys(o).map(Number);
  function tfsaLimit(y) {
    if (y < TFSA_FIRST_YEAR) return 0;
    if (y in TFSA_LIMITS) return TFSA_LIMITS[y];
    return TFSA_LIMITS[Math.max(...years(TFSA_LIMITS))];
  }
  function rrspLimit(y) {
    if (y in RRSP_LIMITS) return RRSP_LIMITS[y];
    const ys = years(RRSP_LIMITS);
    return RRSP_LIMITS[y < Math.min(...ys) ? Math.min(...ys) : Math.max(...ys)];
  }
  const pct18 = (cents) => Math.floor((cents * 18 + 50) / 100);
  const penalty = (excess) => Math.floor((excess + 50) / 100);

  // profile: {birth_year, resident_since, nonresident_years, tfsa_opening:[y,c]|null,
  //           rrsp_opening:[y,c]|null, earned_income:{y:c}, pension_adjustment:{y:c}, fhsa_opened}
  function Tfsa(p) {
    this.p = p; this.avail = 0; this.excess = 0; this.addback = 0; this.buffer = 0;
    if (p.tfsa_opening) this.first_year = p.tfsa_opening[0];
    else {
      let s = Math.max(TFSA_FIRST_YEAR, p.birth_year + 18);
      if (p.resident_since != null) s = Math.max(s, p.resident_since);
      this.first_year = s;
    }
  }
  Tfsa.prototype.eligible = function (y) {
    const p = this.p;
    if (y - p.birth_year < 18 || y < TFSA_FIRST_YEAR) return false;
    if (p.resident_since != null && y < p.resident_since) return false;
    return !(p.nonresident_years || []).includes(y);
  };
  Tfsa.prototype.startYear = function (y) {
    const o = this.p.tfsa_opening;
    if (o && y === o[0]) { this.avail = o[1]; this.excess = 0; this.addback = 0; return o[1]; }
    const nw = this.eligible(y) ? tfsaLimit(y) * 100 : 0;
    const raw = this.avail + nw + this.addback - this.excess;
    this.addback = 0;
    this.avail = Math.max(raw, 0); this.excess = Math.max(-raw, 0);
    return nw;
  };
  Tfsa.prototype.contribute = function (c) {
    const use = Math.min(c, this.avail);
    this.avail -= use; this.excess += c - use;
  };
  Tfsa.prototype.withdraw = function (w) {
    const q = Math.min(w, this.excess);
    this.excess -= q; this.addback += w - q;
  };

  function Rrsp(p) {
    this.p = p; this.avail = 0; this.excess = 0; this.buffer = RRSP_BUFFER * 100;
    const inc = years(p.earned_income || {});
    if (p.rrsp_opening) this.first_year = p.rrsp_opening[0];
    else if (inc.length) this.first_year = Math.min(...inc) + 1;
    else this.first_year = null;
  }
  Rrsp.prototype.newRoom = function (y) {
    const income = (this.p.earned_income || {})[y - 1] || 0;
    const pa = (this.p.pension_adjustment || {})[y - 1] || 0;
    return Math.min(pct18(income), rrspLimit(y) * 100) - pa;
  };
  Rrsp.prototype.startYear = function (y) {
    const o = this.p.rrsp_opening;
    let nw, raw;
    if (o && y === o[0]) { nw = o[1]; raw = nw - this.excess; }
    else { nw = this.newRoom(y); raw = this.avail + nw - this.excess; }
    this.avail = Math.max(raw, 0); this.excess = Math.max(-raw, 0);
    return nw;
  };
  Rrsp.prototype.contribute = Tfsa.prototype.contribute;
  Rrsp.prototype.withdraw = function (w) { this.excess -= Math.min(w, this.excess); };

  function Fhsa(p) {
    this.p = p; this.first_year = p.fhsa_opened == null ? null : p.fhsa_opened;
    this.avail = 0; this.excess = 0; this.lifetime = 0; this.started = false; this.buffer = 0;
  }
  Fhsa.prototype.startYear = function () {
    const carry = this.started ? Math.min(this.avail, FHSA_CARRY_MAX * 100) : 0;
    this.started = true;
    const room = Math.min(FHSA_ANNUAL * 100 + carry, Math.max(FHSA_LIFETIME * 100 - this.lifetime, 0));
    const nw = Math.max(room - carry, 0);
    const raw = room - this.excess;
    this.avail = Math.max(raw, 0); this.excess = Math.max(-raw, 0);
    return nw;
  };
  Fhsa.prototype.contribute = function (c) {
    this.lifetime += c;
    const use = Math.min(c, this.avail);
    this.avail -= use; this.excess += c - use;
  };
  Fhsa.prototype.withdraw = function (w) {
    const q = Math.min(w, this.excess);
    this.excess -= q; this.lifetime -= q;
  };

  const STATES = { tfsa: Tfsa, rrsp: Rrsp, fhsa: Fhsa };
  const yearOf = (d) => Number(d.slice(0, 4));
  const monthOf = (d) => d.slice(0, 7);
  const pad = (n, w) => String(n).padStart(w, "0");

  // events: [{date, account, kind, amount}] ; asOf: "YYYY-MM-DD"
  function track(account, profile, events, asOf) {
    const st = new STATES[account](profile);
    if (st.first_year == null) return null;
    const first = st.first_year;
    let mine = events.filter((e) => e.account === account)
      .map((e, i) => [e, i]).sort((a, b) => (a[0].date < b[0].date ? -1 : a[0].date > b[0].date ? 1 : a[1] - b[1]))
      .map((x) => x[0]);
    const warnings = [];
    const early = mine.filter((e) => yearOf(e.date) < first);
    if (early.length) {
      warnings.push(`${early.length} ${account.toUpperCase()} transaction(s) before ${first} were ignored ` +
        `(they're already counted in your starting room, or the account didn't exist yet).`);
    }
    if (account === "tfsa") {
      for (const e of mine) {
        const y = yearOf(e.date);
        if (e.kind === "contribution" && y >= first && !st.eligible(y) && y - profile.birth_year >= 18) {
          warnings.push(`TFSA contribution on ${e.date} was made while non-resident; ` +
            `the CRA charges a separate 1%/month tax on those until withdrawn.`);
        }
      }
    }
    mine = mine.filter((e) => yearOf(e.date) >= first && e.date <= asOf);

    const asOfYear = yearOf(asOf);
    const rows = [], snaps = [];
    let i = 0;
    for (let y = first; y <= asOfYear; y++) {
      const nw = st.startYear(y);
      snaps.push([`${pad(y, 4)}-01-01`, st.excess, st.avail]);
      const row = { year: y, new_room: nw, room_jan1: st.avail, excess_jan1: st.excess, contributions: 0, withdrawals: 0 };
      while (i < mine.length && yearOf(mine[i].date) === y) {
        const e = mine[i];
        if (e.kind === "contribution") { st.contribute(e.amount); row.contributions += e.amount; }
        else { st.withdraw(e.amount); row.withdrawals += e.amount; }
        snaps.push([e.date, st.excess, st.avail]);
        i++;
      }
      row.room_end = st.avail;
      row.excess_end = st.excess;
      rows.push(row);
    }

    const months = [];
    const timeline = [];
    let j = 0, current = 0, room = 0;
    const endKey = monthOf(asOf);
    for (let y = first, m = 1; `${pad(y, 4)}-${pad(m, 2)}` <= endKey; m === 12 ? (y++, m = 1) : m++) {
      const key = `${pad(y, 4)}-${pad(m, 2)}`;
      if (j < snaps.length && m === 1 && snaps[j][0] === `${key}-01`) { current = snaps[j][1]; room = snaps[j][2]; j++; }
      let highest = current;
      while (j < snaps.length && monthOf(snaps[j][0]) === key) {
        current = snaps[j][1]; room = snaps[j][2];
        highest = Math.max(highest, current);
        j++;
      }
      timeline.push({ month: key, room, excess: current, highest });
      const taxable = Math.max(highest - st.buffer, 0);
      if (taxable > 0) months.push({ month: key, excess: highest, penalty: penalty(taxable) });
    }

    const nxt = Object.assign(Object.create(Object.getPrototypeOf(st)), st);
    nxt.startYear(asOfYear + 1);

    return {
      account, as_of: asOf, room: st.avail, excess: st.excess, buffer: st.buffer,
      years: rows, penalty_months: months,
      total_penalty: months.reduce((s, r) => s + r.penalty, 0), warnings,
      timeline, pending_addback: st.addback || 0,
      next_year: { year: asOfYear + 1, room: nxt.avail, excess: nxt.excess },
    };
  }

  function trackAll(profile, events, asOf) {
    const out = {};
    for (const a of ACCOUNTS) { const r = track(a, profile, events, asOf); if (r) out[a] = r; }
    return out;
  }

  // Try out future contributions/withdrawals before making them.
  function whatIf(account, profile, events, plan, asOf) {
    const past = events.filter((e) => e.date <= asOf);
    const mine = plan.filter((e) => e.account === account && e.date > asOf)
      .map((e, i) => [e, i]).sort((a, b) => (a[0].date < b[0].date ? -1 : a[0].date > b[0].date ? 1 : a[1] - b[1]))
      .map((x) => x[0]);
    // Six months past the last step, so the next 1 January shows.
    const last = mine.reduce((m, e) => (e.date > m ? e.date : m), asOf);
    const n = Number(last.slice(0, 4)) * 12 + Number(last.slice(5, 7)) - 1 + 6;
    const ey = Math.floor(n / 12), em = (n % 12) + 1;
    const days = new Date(Date.UTC(ey, em, 0)).getUTCDate();
    const result = track(account, profile, past.concat(mine), `${pad(ey, 4)}-${pad(em, 2)}-${pad(days, 2)}`);
    if (!result) return null;
    const steps = mine.map((e, i) => {
      const before = track(account, profile, past.concat(mine.slice(0, i)), e.date);
      const r = track(account, profile, past.concat(mine.slice(0, i + 1)), e.date);
      const taxable = Math.max(r.excess - r.buffer, 0);
      return { date: e.date, kind: e.kind, amount: e.amount, room_before: before.room, room_after: r.room, excess_after: r.excess,
        ok: taxable === 0, monthly_penalty: penalty(taxable) };
    });
    return { result, steps };
  }

  // "1,234.50" -> 123450 (half up)
  function toCents(v) {
    const t = String(v).trim().replace(/[,$\s]/g, "");
    if (!/^-?\d*\.?\d*$/.test(t) || t === "" || t === "." || t === "-") throw new Error(`can't read amount ${JSON.stringify(String(v))}`);
    const neg = t.startsWith("-");
    const [whole, frac = ""] = t.replace("-", "").split(".");
    let cents = Number(whole || "0") * 100 + Number((frac + "00").slice(0, 2));
    if (frac.length > 2 && Number(frac[2]) >= 5) cents += 1;
    return neg ? -cents : cents;
  }

  const KIND = { contribution: "contribution", contrib: "contribution", deposit: "contribution", c: "contribution",
    withdrawal: "withdrawal", withdraw: "withdrawal", w: "withdrawal" };

  function parseCsv(text) {
    const lines = text.split(/\r?\n/).filter((l) => l.trim() !== "");
    if (!lines.length) return [];
    const head = lines[0].split(",").map((h) => h.trim().toLowerCase());
    const col = (n) => head.indexOf(n);
    for (const n of ["date", "account", "type", "amount"]) if (col(n) < 0) throw new Error(`missing column "${n}"`);
    return lines.slice(1).map((line, k) => {
      // amounts may be quoted with thousands separators: "1,000"
      const cells = (line.match(/("([^"]*)"|[^,]*)(,|$)/g) || []).map((c) => c.replace(/,$/, "").replace(/^"|"$/g, "").trim());
      const get = (n) => cells[col(n)] || "";
      const e = { date: get("date"), account: get("account").toLowerCase(),
        kind: KIND[get("type").toLowerCase()] || get("type").toLowerCase(), amount: 0 };
      try {
        if (!/^\d{4}-\d{2}-\d{2}$/.test(e.date)) throw new Error(`bad date ${JSON.stringify(e.date)}`);
        if (!ACCOUNTS.includes(e.account)) throw new Error(`unknown account ${JSON.stringify(e.account)}`);
        if (!(e.kind in { contribution: 1, withdrawal: 1 })) throw new Error(`unknown type ${JSON.stringify(e.kind)}`);
        e.amount = toCents(get("amount"));
        if (e.amount <= 0) throw new Error("amount must be positive");
      } catch (err) { throw new Error(`line ${k + 2}: ${err.message}`); }
      return e;
    });
  }

  const api = { track, trackAll, whatIf, toCents, parseCsv, tfsaLimit, rrspLimit, TFSA_LIMITS, RRSP_LIMITS, ACCOUNTS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.RoomCheck = api;
})(typeof self !== "undefined" ? self : this);
