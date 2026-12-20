// Page wiring for RoomCheck. All maths lives in roomcheck.js.
(function () {
  "use strict";
  const RC = window.RoomCheck;
  const $ = (id) => document.getElementById(id);
  const form = $("profile");
  const NAMES = { tfsa: "TFSA", rrsp: "RRSP", fhsa: "FHSA" };
  const FORMS = { tfsa: "RC243", rrsp: "T1-OVP", fhsa: "RC727" };
  const STORE = "roomcheck:v1";
  const today = () => new Date().toISOString().slice(0, 10);

  const EXAMPLE = {
    fields: { birth_year: "1998", resident_since: "2015", nonresident_years: "", tfsa_room: "", tfsa_year: "",
      rrsp_room: "9200", rrsp_year: "2026", rrsp_income: "68000", rrsp_pa: "", fhsa_opened: "2024", as_of: "2026-12-20" },
    csv: [
      "date,account,type,amount",
      "2017-03-01,tfsa,contribution,5500",
      "2019-06-15,tfsa,contribution,12000",
      "2021-02-10,tfsa,withdrawal,8000",
      "2021-09-01,tfsa,contribution,9000",
      "2024-01-15,tfsa,contribution,30000",
      "2024-05-01,fhsa,contribution,8000",
      "2025-03-03,fhsa,contribution,6000",
      "2025-03-10,tfsa,withdrawal,15000",
      "2025-10-01,tfsa,contribution,15000",
      "2026-01-20,tfsa,contribution,7000",
      "2026-02-01,rrsp,contribution,5000",
      "2026-02-14,fhsa,contribution,10000",
      "2026-11-30,rrsp,contribution,6500",
    ].join("\n"),
  };

  function money(c) {
    const s = c < 0 ? "-" : "";
    c = Math.abs(c);
    return `${s}$${Math.floor(c / 100).toLocaleString("en-CA")}.${String(c % 100).padStart(2, "0")}`;
  }
  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  };
  const optInt = (v) => (String(v).trim() === "" ? null : parseInt(v, 10));
  const optCents = (v) => (String(v).trim() === "" ? null : RC.toCents(v));

  function readProfile() {
    const f = Object.fromEntries(new FormData(form).entries());
    const birth = optInt(f.birth_year);
    if (!birth) throw new Error("Enter your birth year.");
    const p = {
      birth_year: birth,
      resident_since: optInt(f.resident_since),
      nonresident_years: f.nonresident_years.split(/[,\s]+/).filter(Boolean).map(Number),
      tfsa_opening: null, rrsp_opening: null, earned_income: {}, pension_adjustment: {},
      fhsa_opened: optInt(f.fhsa_opened),
    };
    const tRoom = optCents(f.tfsa_room), tYear = optInt(f.tfsa_year);
    if (tRoom != null) {
      if (!tYear) throw new Error("Which year is that TFSA room for?");
      p.tfsa_opening = [tYear, tRoom];
    }
    const rRoom = optCents(f.rrsp_room), rYear = optInt(f.rrsp_year);
    if (rRoom != null) {
      if (!rYear) throw new Error("Which tax year is that RRSP deduction limit for?");
      p.rrsp_opening = [rYear, rRoom];
    }
    const inc = optCents(f.rrsp_income), pa = optCents(f.rrsp_pa);
    if (inc != null) {
      if (!rYear) throw new Error("Add the tax year next to your RRSP numbers.");
      p.earned_income[rYear] = inc;
      if (pa != null) p.pension_adjustment[rYear] = pa;
    }
    return { profile: p, asOf: f.as_of || today() };
  }

  function headline(r) {
    const name = NAMES[r.account];
    if (r.excess > 0) {
      const taxable = Math.max(r.excess - r.buffer, 0);
      if (taxable) return ["over", `${name}: you're over by ${money(r.excess)}. That costs ${money(Math.floor((taxable + 50) / 100))} a month until you take it out.`];
      return ["buffer", `${name}: you're ${money(r.excess)} over, inside the $2,000 buffer. No penalty, but don't add more.`];
    }
    if (r.room === 0) return ["buffer", `${name}: you've used all your room. More opens on 1 January.`];
    return ["ok", `${name}: you can put in ${money(r.room)} today.`];
  }

  function renderAccount(r) {
    const card = el("div", "card");
    const [cls, text] = headline(r);
    card.appendChild(el("p", `headline ${cls}`, text));
    if (r.total_penalty) {
      card.appendChild(el("p", null, `Penalties you may owe so far: ${money(r.total_penalty)} over ${r.penalty_months.length} month(s). The CRA asks for these on form ${FORMS[r.account]}.`));
    }
    for (const w of r.warnings) card.appendChild(el("p", "hint", w));

    const det = el("details");
    det.appendChild(el("summary", null, "Year by year"));
    const wrap = el("div", "scroll");
    const t = el("table");
    const hr = el("tr");
    for (const h of ["Year", "New room", "Room 1 Jan", "Put in", "Took out", "Room 31 Dec", "Over by"]) hr.appendChild(el("th", null, h));
    t.appendChild(hr);
    for (const y of r.years) {
      const tr = el("tr", y.excess_end > r.buffer ? "bad" : null);
      for (const v of [String(y.year), money(y.new_room), money(y.room_jan1), money(y.contributions), money(y.withdrawals), money(y.room_end), money(y.excess_end)]) tr.appendChild(el("td", null, v));
      t.appendChild(tr);
    }
    wrap.appendChild(t);
    det.appendChild(wrap);
    card.appendChild(det);

    if (r.penalty_months.length) {
      const d2 = el("details");
      d2.appendChild(el("summary", null, "Penalty by month"));
      const t2 = el("table");
      const h2 = el("tr");
      for (const h of ["Month", "Highest excess", "Penalty"]) h2.appendChild(el("th", null, h));
      t2.appendChild(h2);
      for (const m of r.penalty_months) {
        const tr = el("tr");
        for (const v of [m.month, money(m.excess), money(m.penalty)]) tr.appendChild(el("td", null, v));
        t2.appendChild(tr);
      }
      d2.appendChild(t2);
      card.appendChild(d2);
    }
    return card;
  }

  let last = null;

  function run() {
    const err = $("error");
    err.hidden = true;
    save();
    try {
      const { profile, asOf } = readProfile();
      const events = RC.parseCsv($("csv").value);
      const results = RC.trackAll(profile, events, asOf);
      last = { profile, events, asOf, results };
      const out = $("results");
      out.replaceChildren();
      for (const r of Object.values(results)) out.appendChild(renderAccount(r));
      const sel = $("chk-account");
      sel.replaceChildren();
      for (const a of Object.keys(results)) {
        const o = el("option", null, NAMES[a]);
        o.value = a;
        sel.appendChild(o);
      }
      $("checker").hidden = Object.keys(results).length === 0;
      $("chk-out").textContent = "";
      if (!Object.keys(results).length) out.appendChild(el("p", "card", "Add your RRSP or FHSA details above to see those accounts."));
    } catch (e) {
      err.textContent = e.message;
      err.hidden = false;
    }
  }

  function check() {
    if (!last) return;
    const out = $("chk-out");
    try {
      const account = $("chk-account").value;
      const amount = RC.toCents($("chk-amount").value);
      if (amount <= 0) throw new Error("Enter an amount above zero.");
      const before = last.results[account];
      const trial = last.events.concat([{ date: last.asOf, account, kind: "contribution", amount }]);
      const after = RC.track(account, last.profile, trial, last.asOf);
      if (after.excess === 0) {
        out.textContent = `Yes. ${money(amount)} fits, and you'll have ${money(after.room)} of ${NAMES[account]} room left.`;
      } else {
        const taxable = Math.max(after.excess - after.buffer, 0);
        const most = before.room + Math.max(before.buffer - before.excess, 0);
        out.textContent = taxable
          ? `Careful: that puts you ${money(after.excess)} over. The CRA would charge ${money(Math.floor((taxable + 50) / 100))} a month. The most you can add without a penalty is ${money(most)}.`
          : `That puts you ${money(after.excess)} over, inside the $2,000 RRSP buffer. No penalty, but you can't deduct that part yet.`;
      }
    } catch (e) {
      out.textContent = e.message;
    }
  }

  function addRow() {
    const d = $("add-date").value, amt = $("add-amount").value.trim();
    if (!d || !amt) return;
    let text = $("csv").value.trim();
    if (!text) text = "date,account,type,amount";
    text += `\n${d},${$("add-account").value},${$("add-type").value},${amt.replace(/,/g, "")}`;
    $("csv").value = text;
    $("add-amount").value = "";
    run();
  }

  function save() {
    try {
      localStorage.setItem(STORE, JSON.stringify({ fields: Object.fromEntries(new FormData(form).entries()), csv: $("csv").value }));
    } catch (_) { /* private mode */ }
  }

  function fill(state) {
    for (const [k, v] of Object.entries(state.fields || {})) if (form.elements[k]) form.elements[k].value = v;
    $("csv").value = state.csv || "date,account,type,amount\n";
  }

  $("run").addEventListener("click", run);
  $("chk-btn").addEventListener("click", check);
  $("add-btn").addEventListener("click", addRow);
  $("example").addEventListener("click", () => { fill(EXAMPLE); run(); });
  $("clear").addEventListener("click", () => {
    form.reset();
    form.elements.as_of.value = today();
    $("csv").value = "date,account,type,amount\n";
    $("results").replaceChildren();
    $("checker").hidden = true;
    try { localStorage.removeItem(STORE); } catch (_) { /* ignore */ }
  });
  form.addEventListener("submit", (e) => { e.preventDefault(); run(); });

  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(STORE) || "null"); } catch (_) { saved = null; }
  if (saved) { fill(saved); run(); }
  else { fill(EXAMPLE); form.elements.as_of.value = today(); run(); }
})();
