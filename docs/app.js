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
    plan: [
      { date: "2026-12-28", account: "tfsa", kind: "contribution", amount: 1000000 },
      { date: "2026-12-30", account: "tfsa", kind: "contribution", amount: 500000 },
    ],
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

  // Plain next steps. Mirrors advice() in roomcheck/cli.py.
  function advice(r) {
    const tips = [];
    const nxt = r.next_year;
    const taxable = Math.max(r.excess - r.buffer, 0);
    if (taxable) {
      const monthly = Math.floor((taxable + 50) / 100);
      let tip = `To stop the penalty, withdraw ${money(taxable)} now.`;
      if (nxt.excess <= r.buffer) {
        const left = 12 - Number(r.as_of.slice(5, 7));
        if (left) tip += ` If you wait for 1 January's new room instead, that's ${left} more month(s), about ${money(monthly * left)}.`;
      } else {
        tip += ` New room on 1 January won't cover it, so it keeps costing ${money(monthly)} a month.`;
      }
      tips.push(tip);
    }
    if (r.pending_addback) tips.push(`The ${money(r.pending_addback)} you took out this year comes back as room on 1 January ${nxt.year}, not before.`);
    if (!r.excess || nxt.excess < r.excess) {
      tips.push(`On 1 January ${nxt.year} you'll have ${money(nxt.room)} of room${nxt.excess ? ` (still ${money(nxt.excess)} over).` : "."}`);
    }
    return tips;
  }

  const SVG = "http://www.w3.org/2000/svg";
  function svg(tag, attrs, text) {
    const e = document.createElementNS(SVG, tag);
    for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
    if (text != null) e.textContent = text;
    return e;
  }
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const monthLabel = (k) => `${MONTHS[Number(k.slice(5, 7)) - 1]} ${k.slice(0, 4)}`;
  const shortMoney = (c) => {
    const d = c / 100, a = Math.abs(d);
    const t = a >= 1000 ? `${(a / 1000).toFixed(a >= 10000 ? 0 : 1)}k` : `${Math.round(a)}`;
    return `${d < 0 ? "-" : ""}$${t}`;
  };

  // Room left minus excess, month by month: above zero is room, below zero is
  // over the limit. Actual months are solid, planned months dashed.
  function renderChart(r, planned) {
    const asOfKey = r.as_of.slice(0, 7);
    const pt = (t, planned) => ({ month: t.month, net: t.room - t.highest, room: t.room, excess: t.highest, planned });
    let pts = r.timeline.filter((t) => !planned || t.month < asOfKey).map((t) => pt(t, false));
    if (planned) for (const t of planned.timeline) if (t.month >= asOfKey) pts.push(pt(t, true));
    // Last five years is enough context.
    const startKey = `${Number(asOfKey.slice(0, 4)) - 5}${asOfKey.slice(4)}`;
    pts = pts.filter((p) => p.month > startKey);
    if (pts.length < 2) return null;

    const W = 820, H = 220, L = 56, R = 16, T = 16, B = 28;
    const ys = pts.map((p) => p.net).concat([0]);
    if (r.buffer) ys.push(-r.buffer);
    let lo = Math.min(...ys), hi = Math.max(...ys);
    const pad = (hi - lo || 100000) * 0.08;
    lo -= lo < 0 ? pad : 0; hi += pad;
    const x = (i) => L + (i * (W - L - R)) / (pts.length - 1);
    const y = (v) => T + ((hi - v) * (H - T - B)) / (hi - lo);

    const wrap = el("div", "chart");
    const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
      "aria-label": `${NAMES[r.account]} room by month. Above zero is room you can still use; below zero is over the limit.` });
    // grid + y labels
    const step = niceStep((hi - lo) / 4);
    for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) {
      s.appendChild(svg("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: v === 0 ? "zero" : "grid" }));
      s.appendChild(svg("text", { x: L - 8, y: y(v) + 4, "text-anchor": "end", class: "axis" }, shortMoney(v)));
    }
    if (lo < 0 || hi < 0) s.appendChild(svg("line", { x1: L, x2: W - R, y1: y(0), y2: y(0), class: "zero" }));
    // x labels: each January
    pts.forEach((p, i) => {
      if (p.month.endsWith("-01")) s.appendChild(svg("text", { x: x(i), y: H - 8, "text-anchor": "middle", class: "axis" }, p.month.slice(0, 4)));
    });
    // over-the-limit fill (below zero)
    let d = "";
    pts.forEach((p, i) => { d += `${i ? "L" : "M"}${x(i).toFixed(1)},${y(Math.min(p.net, 0)).toFixed(1)}`; });
    d += `L${x(pts.length - 1).toFixed(1)},${y(0).toFixed(1)}L${x(0).toFixed(1)},${y(0).toFixed(1)}Z`;
    if (pts.some((p) => p.net < 0)) s.appendChild(svg("path", { d, class: "overfill" }));
    if (r.buffer && lo < -r.buffer * 0.5) {
      s.appendChild(svg("line", { x1: L, x2: W - R, y1: y(-r.buffer), y2: y(-r.buffer), class: "buffer" }));
      s.appendChild(svg("text", { x: W - R, y: y(-r.buffer) - 4, "text-anchor": "end", class: "lbl" }, "$2,000 buffer: penalty below this line"));
    }
    // line, split actual / planned
    const path = (from, to, cls) => {
      let dd = "";
      for (let i = from; i <= to; i++) dd += `${i === from ? "M" : "L"}${x(i).toFixed(1)},${y(pts[i].net).toFixed(1)}`;
      s.appendChild(svg("path", { d: dd, class: cls }));
    };
    const firstPlanned = pts.findIndex((p) => p.planned);
    if (firstPlanned === -1) path(0, pts.length - 1, "net");
    else { path(0, firstPlanned - 1, "net"); path(firstPlanned - 1, pts.length - 1, "net planned"); }
    // direct labels
    const lowest = pts.reduce((m, p, i) => (p.net < pts[m].net ? i : m), 0);
    if (pts[lowest].net < 0) {
      s.appendChild(svg("text", { x: x(lowest), y: Math.min(y(pts[lowest].net) + 16, H - B - 2), "text-anchor": "middle", class: "lbl over" },
        `⚠ over by ${shortMoney(-pts[lowest].net)}`));
    }
    if (firstPlanned > 0) {
      const px = x(firstPlanned - 1), right = px > W - 120;
      s.appendChild(svg("text", { x: right ? px - 4 : px + 4, y: T + 2, "text-anchor": right ? "end" : "start", class: "lbl" }, right ? "your plan ↘" : "your plan →"));
    }
    // hover layer
    const cross = svg("line", { y1: T, y2: H - B, class: "cross", visibility: "hidden" });
    const dot = svg("circle", { r: 4, class: "dot", visibility: "hidden" });
    s.appendChild(cross); s.appendChild(dot);
    const hit = svg("rect", { x: L, y: T, width: W - L - R, height: H - T - B, fill: "transparent" });
    s.appendChild(hit);
    const tip = el("div", "tip"); tip.hidden = true;
    const move = (ev) => {
      const box = s.getBoundingClientRect();
      const vx = ((ev.clientX - box.left) / box.width) * W;
      const i = Math.max(0, Math.min(pts.length - 1, Math.round(((vx - L) / (W - L - R)) * (pts.length - 1))));
      const p = pts[i];
      cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
      dot.setAttribute("cx", x(i)); dot.setAttribute("cy", y(p.net)); dot.setAttribute("visibility", "visible");
      tip.textContent = `${monthLabel(p.month)}${p.planned ? " (plan)" : ""}: ` +
        (p.excess > 0 ? `over by ${money(p.excess)}` : `${money(p.room)} room`);
      tip.style.left = `${(x(i) / W) * box.width}px`;
      tip.style.top = `${(y(p.net) / H) * box.height}px`;
      tip.hidden = false;
    };
    hit.addEventListener("mousemove", move);
    hit.addEventListener("mouseleave", () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden"); });
    wrap.appendChild(s);
    wrap.appendChild(tip);
    return wrap;
  }
  function niceStep(raw) {
    const p = Math.pow(10, Math.floor(Math.log10(Math.max(raw, 1))));
    for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= raw) return m * p;
    return 10 * p;
  }

  function renderAccount(r, planned) {
    const card = el("div", "card");
    const [cls, text] = headline(r);
    card.appendChild(el("p", `headline ${cls}`, text));
    if (r.total_penalty) {
      card.appendChild(el("p", null, `Penalties you may owe so far: ${money(r.total_penalty)} over ${r.penalty_months.length} month(s). The CRA asks for these on form ${FORMS[r.account]}.`));
    }
    const tips = advice(r);
    if (tips.length) {
      const ul = el("ul", "tips");
      for (const t of tips) ul.appendChild(el("li", null, t));
      card.appendChild(ul);
    }
    const chart = renderChart(r, planned);
    if (chart) {
      card.appendChild(chart);
      card.appendChild(el("p", "hint", "Room left by month. Below zero means over the limit." + (planned ? " Dashed = your plan." : "")));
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
  let plan = [];

  function render() {
    const { profile, events, asOf, results } = last;
    const out = $("results");
    out.replaceChildren();
    const steps = $("plan-steps");
    steps.replaceChildren();
    const all = [];
    for (const [a, r] of Object.entries(results)) {
      const wi = plan.some((e) => e.account === a) ? RC.whatIf(a, profile, events, plan, asOf) : null;
      out.appendChild(renderAccount(r, wi && wi.result));
      if (wi) for (const st of wi.steps) all.push([a, st]);
    }
    all.sort((x, y) => (x[1].date < y[1].date ? -1 : x[1].date > y[1].date ? 1 : 0));
    for (const [a, st] of all) steps.appendChild(renderStep(a, st));
    if (!Object.keys(results).length) out.appendChild(el("p", "card", "Add your RRSP or FHSA details above to see those accounts."));
  }

  function renderStep(account, st) {
    const li = el("li");
    const verb = st.kind === "contribution" ? "Put" : "Take out";
    li.appendChild(el("span", null, `${st.date}: ${verb} ${money(st.amount)} ${st.kind === "contribution" ? "in" : "of"} your ${NAMES[account]}. `));
    if (st.ok) {
      li.appendChild(el("span", "good", "✓ Fine. "));
      li.appendChild(el("span", null, st.excess_after ? `${money(st.excess_after)} over, but inside the $2,000 buffer.` : `${money(st.room_after)} of room left after.`));
    } else {
      li.appendChild(el("span", "bad", `✗ Over by ${money(st.excess_after)}: ${money(st.monthly_penalty)} a month. `));
      li.appendChild(el("span", null, `Only ${money(st.room_before)} fits that day.`));
    }
    return li;
  }

  function run() {
    const err = $("error");
    err.hidden = true;
    save();
    try {
      const { profile, asOf } = readProfile();
      const events = RC.parseCsv($("csv").value);
      const results = RC.trackAll(profile, events, asOf);
      last = { profile, events, asOf, results };
      const sel = $("plan-account");
      const keep = sel.value;
      sel.replaceChildren();
      for (const a of Object.keys(results)) {
        const o = el("option", null, NAMES[a]);
        o.value = a;
        sel.appendChild(o);
      }
      if (keep && results[keep]) sel.value = keep;
      $("planner").hidden = Object.keys(results).length === 0;
      if (!$("plan-date").value) $("plan-date").value = asOf;
      render();
    } catch (e) {
      err.textContent = e.message;
      err.hidden = false;
    }
  }

  function addPlan() {
    if (!last) return;
    try {
      const date = $("plan-date").value;
      const amount = RC.toCents($("plan-amount").value);
      if (!date) throw new Error("Pick a date.");
      if (date <= last.asOf) throw new Error("Plans are for after today. Add past transactions to your history above.");
      if (amount <= 0) throw new Error("Enter an amount above zero.");
      plan.push({ date, account: $("plan-account").value, kind: $("plan-type").value, amount });
      $("plan-amount").value = "";
      $("error").hidden = true;
      save();
      render();
    } catch (e) {
      $("error").textContent = e.message;
      $("error").hidden = false;
      $("planner").scrollIntoView({ block: "nearest" });
    }
  }

  function importFile(file) {
    const out = $("import-result");
    const reader = new FileReader();
    reader.addEventListener("load", () => {
      out.replaceChildren();
      out.hidden = false;
      try {
        const acct = $("import-account").value || null;
        const r = RC.importCsv(String(reader.result), acct);
        // Merge with what's already there, without duplicating identical rows.
        const key = (e) => `${e.date}|${e.account}|${e.kind}|${e.amount}`;
        let existing = [];
        try { existing = RC.parseCsv($("csv").value); } catch (_) { existing = []; }
        const have = new Set(existing.map(key));
        const fresh = RC.toRoomcheckCsv(r.events.filter((e) => !have.has(key(e)))).trim().split("\n").slice(1);
        let text = $("csv").value.trim() || "date,account,type,amount";
        if (fresh.length) text += "\n" + fresh.join("\n");
        $("csv").value = text;
        const cols = [r.columns.date, r.columns.amount || [r.columns.credit, r.columns.debit].filter(Boolean).join(" / "),
          r.columns.account, ...r.columns.description].filter(Boolean);
        out.appendChild(el("p", null, `Added ${fresh.length} transaction(s) from ${file.name}` +
          (r.events.length > fresh.length ? ` (${r.events.length - fresh.length} were already listed)` : "") +
          `. Read columns: ${cols.join(", ")}.`));
        if (r.skipped.length) {
          const det = el("details");
          det.appendChild(el("summary", null, `Skipped ${r.skipped.length} row(s): see why`));
          const ul = el("ul");
          for (const sk of r.skipped) ul.appendChild(el("li", null, `Line ${sk.line}: ${sk.reason}. ${sk.text}`));
          det.appendChild(ul);
          out.appendChild(det);
        }
        run();
      } catch (e) {
        out.appendChild(el("p", "bad", `Couldn't read ${file.name}: ${e.message}`));
      }
    });
    reader.readAsText(file);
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
      localStorage.setItem(STORE, JSON.stringify({ fields: Object.fromEntries(new FormData(form).entries()), csv: $("csv").value, plan }));
    } catch (_) { /* private mode */ }
  }

  function fill(state) {
    for (const [k, v] of Object.entries(state.fields || {})) if (form.elements[k]) form.elements[k].value = v;
    $("csv").value = state.csv || "date,account,type,amount\n";
    plan = Array.isArray(state.plan) ? state.plan.slice() : [];
  }

  $("run").addEventListener("click", run);
  $("plan-add").addEventListener("click", addPlan);
  const drop = $("import-drop");
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("dragging"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("dragging"));
  drop.addEventListener("drop", (e) => {
    e.preventDefault();
    drop.classList.remove("dragging");
    const f = e.dataTransfer.files[0];
    if (f) importFile(f);
  });
  $("import-file").addEventListener("change", (e) => { const f = e.target.files[0]; if (f) importFile(f); e.target.value = ""; });
  $("plan-clear").addEventListener("click", () => { plan = []; save(); if (last) render(); });
  $("add-btn").addEventListener("click", addRow);
  $("example").addEventListener("click", () => { fill(EXAMPLE); run(); });
  $("clear").addEventListener("click", () => {
    form.reset();
    form.elements.as_of.value = today();
    $("csv").value = "date,account,type,amount\n";
    $("results").replaceChildren();
    $("planner").hidden = true;
    plan = [];
    try { localStorage.removeItem(STORE); } catch (_) { /* ignore */ }
  });
  form.addEventListener("submit", (e) => { e.preventDefault(); run(); });

  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(STORE) || "null"); } catch (_) { saved = null; }
  if (saved) { fill(saved); run(); }
  else { fill(EXAMPLE); form.elements.as_of.value = today(); run(); }
})();
