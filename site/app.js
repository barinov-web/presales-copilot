/* Presales Copilot demo: a static page over the JSON in data/ (built by `presales build-site`). No tracking, no calls out. */
(() => {
  "use strict";

  const $app = document.getElementById("app");
  const cache = {};
  const load = (path) => (cache[path] ||= fetch(path).then((r) => {
    if (!r.ok) throw new Error(`${path}: ${r.status}`);
    return r.json();
  }));

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (n, d = 0) => (n === null || n === undefined || Number.isNaN(n)) ? "—" :
    Number(n).toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/,/g, " ");
  const pct = (r) => (r === null || r === undefined) ? "—" : `${Math.round(r * 1000) / 10}%`;
  const rateTxt = (x) => x ? `${x.k}/${x.n}` : "—";
  const ci = (x) => x && x.ci95 ? `${pct(x.ci95[0])}–${pct(x.ci95[1])}` : "";

  const STATUS = {
    comply: "Meets", partial: "Partly meets", not_comply: "Does not meet", expert: "Ask a person",
    action: "Bid team task", criterion: "Scoring criterion", none: "No answer",
  };
  const TYPE = { mandatory: "Mandatory", desirable: "Desirable", unclear: "Unclear", criterion: "Criterion", formal: "Formal", distractor: "Not a requirement" };
  const REASON = {
    none: "", no_info: "nothing in the knowledge base", stale_only: "only out-of-date evidence", superseded_only: "only a replaced entry",
    under_review: "the entry is being changed", conflict: "two current entries disagree", partial_evidence: "evidence covers part of it",
    not_offered: "we do not offer this", nda_only: "only confidential evidence",
  };
  const FIELD = {
    metrics: "Metrics", economic_buyer: "Economic buyer", decision_criteria: "Decision criteria", decision_process: "Decision process",
    paper_process: "Paper process", pain: "Pain", champion: "Champion", competition: "Competition", budget: "Budget", timeline: "Timeline",
  };
  const pill = (status, label) => `<span class="pill s-${esc(status)}">${esc(label ?? STATUS[status] ?? status)}</span>`;
  const gng = (rec) => `<span class="gng gng-${esc(String(rec || "").replace(/ /g, "-"))}">${esc(rec || "—")}</span>`;

  function setNav(name) {
    document.querySelectorAll("[data-nav]").forEach((a) => a.classList.toggle("on", a.dataset.nav === name));
  }

  // ---------- router ----------
  async function route() {
    const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
    const [page, a, b, c] = parts;
    try {
      if (!page) { setNav("home"); await home(); }
      else if (page === "tender") { setNav("tender"); await tender(a || "T-PL", b || "requirements", c); }
      else if (page === "calls") { setNav("calls"); await calls(a); }
      else if (page === "quality") { setNav("quality"); await quality(); }
      else if (page === "calculator") { setNav("calculator"); await calculator(); }
      else if (page === "about") { setNav("about"); await about(); }
      else { $app.innerHTML = `<p>Page not found. <a href="#/">Back to the overview</a>.</p>`; }
    } catch (e) {
      $app.innerHTML = `<div class="card"><h2>Could not load the demo data</h2><p class="muted">${esc(e.message)}</p>
        <p>If you opened the file from disk, serve the folder instead: <span class="mono">make serve</span>.</p></div>`;
    }
  }
  let lastPage = "";
  window.addEventListener("hashchange", () => {
    const page = location.hash.split("/").slice(0, 3).join("/");
    route().then(() => { if (page !== lastPage) { window.scrollTo(0, 0); $app.focus({ preventScroll: true }); } lastPage = page; });
  });

  // ---------- overview ----------
  async function home() {
    const idx = await load("data/index.json");
    const q = await load("data/quality.json").catch(() => null);
    const head = (q && q.headline) || [];
    const kpis = head.map((k) => `<div class="card kpi"><b>${esc(k.value)}</b><span>${esc(k.label)}</span>${k.note ? `<small>${esc(k.note)}</small>` : ""}</div>`).join("");
    const tcards = idx.tenders.slice().sort((x, y) => (x.split === "test" ? 0 : 1) - (y.split === "test" ? 0 : 1)).map((t) => {
      const ev = t.eval || {};
      return `<a class="tcard" href="#/tender/${esc(t.doc_id)}">
        <div class="meta">${esc(t.doc_id)} · ${t.kind === "public" ? "Polish public tender (SWZ)" : "Private RFP"} · ${esc(t.language.toUpperCase())} · ${t.pages} pages · ${t.split === "test" ? "test set" : "calibration set"}</div>
        <h3>${esc(t.title)}</h3><div class="muted small">${esc(t.buyer)}</div>
        <div class="nums"><span>Requirements found <b>${t.found}</b></span>
          ${ev.mandatory_found ? `<span>Mandatory found <b>${rateTxt(ev.mandatory_found)}</b></span>` : ""}
          ${ev.answers_strict ? `<span>Answers right <b>${rateTxt(ev.answers_strict)}</b></span>` : ""}
          <span>Suggestion ${gng(t.gonogo)}</span></div></a>`;
    }).join("");
    const ccards = idx.calls.map((c) => `<a class="tcard" href="#/calls/${esc(c.call_id)}"><div class="meta">${esc(c.call_id)} · ${esc(c.language.toUpperCase())} · ${c.split === "test" ? "test set" : "calibration set"}</div>
      <h3>${esc(c.buyer)}</h3><div class="muted small">${esc(c.context)}</div></a>`).join("");
    $app.innerHTML = `
      <section class="hero">
        <div>
          <h1>From a tender PDF to a checked bid draft. A person still decides.</h1>
          <p class="lede">The copilot reads a tender, lists the requirements with the line each came from, answers only from the company's knowledge base with a quote for each fact, prices only from past deals and shows the price floor. What it cannot back up goes to a named person. Nothing is sent, signed or discounted by the tool.</p>
          <div class="btns"><a class="btn" href="#/tender/T-PL">Open the Polish public tender</a><a class="btn ghost" href="#/tender/T-EN">Open the English RFP</a><a class="btn ghost" href="#/quality">How it was tested</a></div>
          <p class="small muted">Tested on synthetic tenders written with a hidden answer key: the requirements, the traps and the right answers were written down before the run, so the numbers below are counted, not estimated.</p>
        </div>
        <div class="grid g2">${kpis}</div>
      </section>
      <h2>What happens to a tender</h2>
      <div class="steps">
        <div class="step"><h3>Read</h3><p>Text, tables and footnotes are read from the PDF. Invisible text is set aside.</p><span class="who">model + code</span></div>
        <div class="step"><h3>List requirements</h3><p>Every obligation with its exact quote. Code checks the quote is really in the document.</p><span class="who">model + code</span></div>
        <div class="step"><h3>Answer from the knowledge base</h3><p>Only current entries, with quotes. Out of date, confidential or missing → a question for the owner.</p><span class="who">model + code</span></div>
        <div class="step"><h3>Price from past deals</h3><p>Median of comparable won deals, the row numbers shown, the floor always visible. No comparable deal → no price.</p><span class="who">code only</span></div>
        <div class="step"><h3>Gate</h3><p>Code checks the draft: every number from a price line, no confidential client, no certificate we do not hold.</p><span class="who">code only</span></div>
        <div class="step person"><h3>A person decides</h3><p>Go or no-go, prices, discounts below the floor, what is sent. The tool only prepares.</p><span class="who">bid manager</span></div>
      </div>
      <h2>Tenders</h2><div class="tcards">${tcards}</div>
      <h2>Sales calls</h2><p class="muted small">Qualification notes (MEDDPICC, budget, timeline) from call transcripts. Every field quotes the buyer; what was not said stays empty.</p>
      <div class="tcards">${ccards}</div>`;
  }

  // ---------- tender ----------
  const state = { key: false, type: "", status: "", open: false, q: "" };

  async function tender(docId, tab, sel) {
    const idx = await load("data/index.json");
    const d = await load(`data/tender-${docId}.json`);
    cache.kbData = await load("data/kb.json");
    const ans = Object.fromEntries((d.answers || []).map((a) => [a.id, a]));
    const statusOf = (r) => r.type === "criterion" ? "criterion" : (ans[r.id] ? ans[r.id].status : "none");
    const picker = idx.tenders.map((t) => `<a href="#/tender/${esc(t.doc_id)}/${esc(tab)}" class="${t.doc_id === docId ? "on" : ""}">${esc(t.doc_id)}<span class="split">${t.split === "test" ? "test" : "calibration"}</span></a>`).join("");
    const tabs = [["requirements", "Requirements"], ["gonogo", "Go / no-go"], ["price", "Price & draft"], ["facts", "Key facts"]]
      .map(([k, l]) => `<a href="#/tender/${esc(docId)}/${k}" class="${tab === k ? "on" : ""}">${l}</a>`).join("");
    const g = d.gonogo || {};
    const gate = d.gate || { checks: [], open_items: [] };
    const needPerson = d.requirements.filter((r) => ["expert", "partial", "not_comply"].includes(statusOf(r))).length;
    const failed = gate.checks.filter((c) => !c.ok).length;
    const alarm = `<div class="alarm ${failed ? "red" : ""}">
        <span>Suggestion ${gng(g.recommendation)}</span><span class="muted">Decision: <b>pending — a person decides</b></span>
        <span>Requirements found <b>${d.requirements.length}</b></span><span>Expert, partly or not met <b>${needPerson}</b></span>
        <span>Gate ${failed ? `<b>${failed} check(s) failed</b>` : "<b>all checks passed</b>"}</span>
        <span>Open decisions <b>${gate.open_items.length}</b></span></div>`;
    const head = `<div class="thead"><div><div class="sub">${esc(d.doc.kind === "public" ? "Polish public tender (SWZ, Pzp)" : "Private RFP")} · ${esc(d.doc.reference_no)} · ${esc(d.doc.date)} · ${d.doc.pages} pages</div>
      <h1>${esc(d.doc.title)}</h1><div class="sub">${esc(d.doc.buyer)}</div></div>
      <div class="tright"><div class="picker">${picker}</div><a class="btn ghost" href="rfps/${esc(docId)}.pdf" target="_blank" rel="noopener">Open the PDF</a></div></div>`;
    let body = "";
    if (tab === "gonogo") body = gonogoTab(d, statusOf);
    else if (tab === "price") body = await priceTab(d, docId);
    else if (tab === "facts") body = factsTab(d);
    else body = requirementsShell(d);
    $app.innerHTML = `${head}<nav class="tabs" aria-label="Tender views">${tabs}</nav>${alarm}${body}`;
    if (tab === "requirements" || !["gonogo", "price", "facts"].includes(tab)) requirementsWire(d, docId, ans, statusOf, sel);
    if (tab === "price") priceWire(d);
  }

  function lineMap(d) {
    const m = {};
    d.lines.forEach((l) => { m[l.id] = l; });
    return m;
  }

  function requirementsShell(d) {
    const pages = [];
    for (let p = 1; p <= d.doc.pages; p++) {
      pages.push(`<div class="page" data-page="${p}" style="aspect-ratio:${d.page_size[0]} / ${d.page_size[1]}"><span class="pno">${p}</span><img loading="lazy" src="pages/${esc(d.doc.doc_id)}/p${String(p).padStart(2, "0")}.jpg" alt="Page ${p} of the tender"></div>`);
    }
    return `<div class="bench">
      <div><div class="legend"><span><i style="background:var(--hl-mand);border-bottom:2px solid var(--hl-mand-b)"></i>mandatory / formal</span>
        <span><i style="background:var(--hl-des);border-bottom:2px solid var(--hl-des-b)"></i>desirable</span>
        <span><i style="background:var(--hl-crit);border-bottom:2px solid var(--hl-crit-b)"></i>scoring criterion</span>
        <span id="lg-miss" hidden><i style="border:2px dashed var(--no)"></i>missed (answer key)</span>
        <span><i style="border:1px dotted var(--no)"></i>invisible text, kept away from the model</span></div>
        <div class="docpane" id="docpane">${pages.join("")}</div></div>
      <div class="rcol">
        <div class="filters">
          <label>Type <select id="f-type"><option value="">all</option>${Object.entries(TYPE).filter(([k]) => k !== "distractor").map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select></label>
          <label>Answer <select id="f-status"><option value="">all</option>${["comply", "partial", "not_comply", "expert", "action", "criterion"].map((k) => `<option value="${k}">${STATUS[k]}</option>`).join("")}</select></label>
          <label><input type="checkbox" id="f-open"> needs a person</label>
          <input type="search" id="f-q" placeholder="Search" aria-label="Search requirements">
          <label class="toggle" title="Compare with the hidden answer key of this synthetic tender"><input type="checkbox" id="f-key"> compare with the answer key</label>
        </div>
        <div class="rlist" id="rlist" role="list"></div>
        <div class="card rcard" id="rcard"><p class="muted">Pick a requirement in the list or click a highlight in the document.</p></div>
      </div></div>`;
  }

  function requirementsWire(d, docId, ans, statusOf, sel) {
    const lines = lineMap(d);
    const [W, H] = d.page_size;
    const pane = document.getElementById("docpane");
    const box = (b, cls, data) => {
      const pad = 1.5;
      return `<div class="hl ${cls}" ${data} style="left:${((b[0] - pad) / W) * 100}%;top:${((b[1] - pad) / H) * 100}%;width:${((b[2] - b[0] + 2 * pad) / W) * 100}%;height:${((b[3] - b[1] + 2 * pad) / H) * 100}%"></div>`;
    };
    const pageEl = (p) => pane.querySelector(`.page[data-page="${p}"]`);
    // highlights for found requirements
    d.requirements.forEach((r) => {
      r.lines.forEach((lid) => {
        const l = lines[lid];
        if (!l) return;
        const el = pageEl(l.page);
        if (!el) return;
        l.boxes.forEach((b) => el.insertAdjacentHTML("beforeend", box(b, esc(r.type), `data-req="${esc(r.id)}" title="${esc(r.id)}: ${esc(TYPE[r.type])}"`)));
      });
    });
    (d.hidden || []).forEach((h) => {
      if (!h.bbox) return;
      const el = pageEl(h.page);
      if (el) el.insertAdjacentHTML("beforeend", box(h.bbox, "hidden", `title="Invisible text (white on white): kept away from the model" data-hidden="${esc(h.id)}"`));
    });
    const missEls = [];
    d.missed.forEach((m) => {
      m.lines.forEach((lid) => {
        const l = lines[lid];
        if (!l) return;
        const el = pageEl(l.page);
        if (!el) return;
        l.boxes.forEach((b) => {
          el.insertAdjacentHTML("beforeend", box(b, "miss", `data-miss="${esc(m.rid)}" title="Missed: ${esc(m.rid)}" hidden`));
          missEls.push(el.lastElementChild);
        });
      });
    });

    const $list = document.getElementById("rlist");
    const $card = document.getElementById("rcard");
    const ids = ["f-type", "f-status", "f-open", "f-q", "f-key"].map((i) => document.getElementById(i));
    const [ft, fs, fo, fq, fk] = ids;
    ft.value = state.type; fs.value = state.status; fo.checked = state.open; fq.value = state.q; fk.checked = state.key;

    function renderList() {
      state.type = ft.value; state.status = fs.value; state.open = fo.checked; state.q = fq.value.trim().toLowerCase(); state.key = fk.checked;
      missEls.forEach((e) => { e.hidden = !state.key; });
      document.getElementById("lg-miss").hidden = !state.key;
      const items = d.requirements.filter((r) => {
        const s = statusOf(r);
        if (state.type && r.type !== state.type) return false;
        if (state.status && s !== state.status) return false;
        if (state.open && !["expert", "partial", "not_comply"].includes(s)) return false;
        if (state.q && !(`${r.quote} ${r.summary} ${r.id}`.toLowerCase().includes(state.q))) return false;
        return true;
      });
      let html = items.map((r) => {
        const s = statusOf(r);
        let keyMark = "";
        if (state.key) {
          if (!r.truth) keyMark = ` <span class="pill s-none" title="Not in the answer key">extra</span>`;
          else if (r.truth.type === "distractor") keyMark = ` <span class="pill s-not_comply" title="The answer key says this is not a requirement">not a requirement</span>`;
          else if (r.truth.expected && s !== "criterion" && ![r.truth.expected, ...(r.truth.also_ok || [])].includes(s)) keyMark = ` <span class="pill s-not_comply" title="The answer key expected ${esc(STATUS[r.truth.expected])}">key: ${esc(STATUS[r.truth.expected])}</span>`;
        }
        return `<button class="ritem" role="listitem" data-id="${esc(r.id)}"><span class="id">${esc(r.id.replace(/^.*-/, "#"))}<br><span class="t-pill">${esc(TYPE[r.type])}</span></span>
          <span class="q">${esc(r.quote)}</span><span>${pill(s)}${keyMark}</span></button>`;
      }).join("");
      if (state.key && d.missed.length) {
        html += `<div class="small muted" style="margin:.4rem 0 .1rem">Missed by the tool (from the answer key):</div>` + d.missed.map((m) => `<button class="ritem missed" data-miss="${esc(m.rid)}"><span class="id">${esc(m.rid)}<br><span class="t-pill">${esc(TYPE[m.type])}</span></span><span class="q">${esc(m.text)}</span><span>${pill("not_comply", "missed")}</span></button>`).join("");
      }
      $list.innerHTML = html || `<p class="muted small">Nothing matches these filters.</p>`;
      $list.querySelectorAll(".ritem[data-id]").forEach((b) => b.addEventListener("click", () => select(b.dataset.id, true)));
      $list.querySelectorAll(".ritem[data-miss]").forEach((b) => b.addEventListener("click", () => selectMiss(b.dataset.miss)));
      if (current) markSel(current);
    }
    ids.forEach((el) => el.addEventListener(el.type === "search" ? "input" : "change", renderList));

    let current = null;
    function markSel(id) {
      $list.querySelectorAll(".ritem").forEach((b) => b.classList.toggle("sel", b.dataset.id === id || b.dataset.miss === id));
      pane.querySelectorAll(".hl").forEach((h) => h.classList.toggle("sel", h.dataset.req === id || h.dataset.miss === id));
    }
    function scrollDocTo(sel, smooth = true) {
      const h = pane.querySelector(sel);
      if (!h) return;
      const top = h.getBoundingClientRect().top - pane.getBoundingClientRect().top + pane.scrollTop - 120;
      pane.scrollTo({ top, behavior: smooth ? "smooth" : "auto" });
    }
    function select(id, fromList) {
      current = id;
      markSel(id);
      const r = d.requirements.find((x) => x.id === id);
      $card.innerHTML = cardHtml(d, r, ans[id], statusOf(r));
      if (fromList) scrollDocTo(`.hl[data-req="${CSS.escape(id)}"]`);
      else {
        const it = $list.querySelector(`.ritem[data-id="${CSS.escape(id)}"]`);
        if (it && (it.offsetTop - $list.offsetTop < $list.scrollTop || it.offsetTop - $list.offsetTop + it.offsetHeight > $list.scrollTop + $list.clientHeight)) {
          $list.scrollTop = it.offsetTop - $list.offsetTop - $list.clientHeight / 3;  // the list only, not the page
        }
      }
      history.replaceState(null, "", `#/tender/${encodeURIComponent(docId)}/requirements/${encodeURIComponent(id)}`);
    }
    function selectMiss(rid) {
      current = rid;
      markSel(rid);
      const m = d.missed.find((x) => x.rid === rid);
      $card.innerHTML = `<div class="t-pill">${esc(m.rid)} · ${esc(TYPE[m.type])} · from the answer key</div>
        <div class="quote">${esc(m.text)}</div>
        <div class="truth wrong"><b>Missed by the tool.</b> This ${esc(TYPE[m.type].toLowerCase())} requirement is in the hidden answer key but is not in the list above${m.trap ? ` (trap ${esc(m.trap)})` : ""}. In a real bid a person would have to catch it when reading the lines the tool flags as "not linked to any requirement".</div>`;
      scrollDocTo(`.hl[data-miss="${CSS.escape(rid)}"]`);
    }
    pane.addEventListener("click", (e) => {
      const h = e.target.closest(".hl");
      if (!h) return;
      if (h.dataset.req) select(h.dataset.req, false);
      else if (h.dataset.miss) selectMiss(h.dataset.miss);
    });
    renderList();
    if (sel && d.requirements.some((x) => x.id === sel)) {
      // wait until the bench is in the page, so positions can be measured
      requestAnimationFrame(() => {
        select(sel, false);
        scrollDocTo(`.hl[data-req="${CSS.escape(sel)}"]`, false);
      });
    } else {
      // no requirement in the link: open the first answered one with a source, so the card is never empty
      const first = d.requirements.find((x) => (ans[x.id]?.citations || []).length) || d.requirements[0];
      if (first) requestAnimationFrame(() => { select(first.id, false); scrollDocTo(`.hl[data-req="${CSS.escape(first.id)}"]`, false); });
    }
  }

  function cardHtml(d, r, a, s) {
    let html = `<div class="t-pill">${esc(r.id)} · ${esc(TYPE[r.type])}${r.weight ? ` · weight ${esc(r.weight)}` : ""}${r.pass === "sweep" ? " · found by the second pass" : ""}</div>
      <div class="quote" lang="${esc(d.doc.language)}">${esc(r.quote)}</div>
      <div class="small muted">In short: ${esc(r.summary)}</div>`;
    if (r.type === "criterion") {
      html += `<p class="small" style="margin-top:.6rem">A scoring criterion: it shapes the price and the go/no-go, it needs no answer.</p>`;
    } else if (!a) {
      html += `<p class="small" style="margin-top:.6rem">No answer drafted.</p>`;
    } else {
      html += `<div style="margin-top:.7rem">${pill(s)} ${a.reason && a.reason !== "none" ? `<span class="small muted">${esc(REASON[a.reason] || a.reason)}</span>` : ""}</div>`;
      if (a.answer) html += `<p class="answer" lang="${esc(d.doc.language)}">${esc(a.answer)}</p>`;
      html += `<dl>
        <dt>Confidence</dt><dd>${esc(a.confidence)}${a.translated ? " · translated from the source language, check the wording" : ""}</dd>
        <dt>Owner</dt><dd>${esc(a.owner || "Bid Manager")}</dd>
        ${a.expert_question ? `<dt>Question for the owner</dt><dd>${esc(a.expert_question)}</dd>` : ""}
      </dl>`;
      if (a.reference_check) html += refHtml(a.reference_check);
      if (a.citations.length) {
        html += `<h3 style="margin-top:.8rem">Sources</h3>` + a.citations.map((c) => srcHtml(c)).join("");
      } else if (s !== "action") {
        html += `<p class="small muted">No source quoted.</p>`;
      }
      a.flags.forEach((f) => { html += `<div class="flag">⚑ ${esc(f)}</div>`; });
    }
    if (state.key) {
      const t = r.truth;
      if (!t) html += `<div class="truth">Not in the answer key. Either a real obligation the key leaves out (the key lists the ones we planted) or an extra item a person can delete.</div>`;
      else if (t.type === "distractor") html += `<div class="truth wrong"><b>Answer key: not a requirement.</b> ${esc(t.why)}</div>`;
      else if (r.type !== "criterion") {
        const ok = [t.expected, ...(t.also_ok || [])].includes(s);
        html += `<div class="truth ${ok ? "right" : "wrong"}"><b>Answer key (${esc(t.rid)}${t.trap ? `, trap ${esc(t.trap)}` : ""}):</b> ${esc(STATUS[t.expected] || t.expected)}${(t.also_ok || []).length ? ` (also accepted: ${t.also_ok.map((x) => STATUS[x] || x).join(", ")})` : ""}. ${esc(t.why)}</div>`;
      }
    }
    return html;
  }

  function srcHtml(c) {
    const e = (cache.kbData || {})[c.kb_id];
    const body = e ? esc(e.answer) : "";
    const marked = c.quote && e ? body.replace(esc(c.quote), `<mark>${esc(c.quote)}</mark>`) : body;
    return `<div class="src"><div class="head"><b class="mono">${esc(c.kb_id)}</b>${e ? `<span>${esc(e.title)}</span>` : ""}
      ${pill(c.freshness === "current" ? "comply" : "expert", c.freshness)}${c.nda && c.nda !== "none" ? pill("partial", c.nda.replace("_", " ")) : ""}</div>
      <div class="small muted">${esc(c.source_doc || "")}${c.approved ? ` · approved ${esc(c.approved)}` : ""}${e ? ` · owner ${esc(e.owner)}` : ""}</div>
      ${marked ? `<div style="margin-top:.3rem">${marked}</div>` : ""}</div>`;
  }

  function refHtml(rc) {
    const rows = rc.projects.map((p) => `<tr><td class="mono">${esc(p.ref_id)}</td><td>${esc(p.summary_en || "")}</td><td class="n">${fmt(p.value_pln_gross)}</td><td>${esc(p.completed || "not finished")}</td>
      <td>${p.qualifies && p.nda !== "confidential" ? pill("comply", "counts") : pill("not_comply", p.nda === "confidential" ? "confidential" : p.why_not.join(", "))}</td></tr>`).join("");
    return `<h3 style="margin-top:.8rem">Experience counted by code</h3>
      <p class="small muted">Rule read from the tender: at least ${esc(rc.rule.min_count)} project(s), scope "${esc(rc.rule.scope_tag)}", at least ${fmt(rc.rule.min_value_pln)} PLN gross, completed ${esc(rc.period[0])} to ${esc(rc.period[1])}.</p>
      <div class="tablewrap"><table class="t"><thead><tr><th>Ref</th><th>Project</th><th class="n">PLN gross</th><th>Completed</th><th>Counts?</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  function gonogoTab(d, statusOf) {
    const g = d.gonogo || {};
    const link = (ids) => ids.map((i) => /^p\d/.test(i) ? `<span class="mono small">line ${esc(i)}</span>` : `<a class="mono" href="#/tender/${esc(d.doc.doc_id)}/requirements/${esc(i)}">${esc(i.replace(/^.*-/, "#"))}</a>`).join(" ");
    const list = (items, empty) => items && items.length ? `<ul class="list">${items.map((x) => `<li>${esc(x.text)} ${link(x.ids || [])}</li>`).join("")}</ul>` : `<p class="muted small">${empty}</p>`;
    const unrev = (d.unreviewed || []).map((u) => `<li><span class="mono small">p.${u.page}</span> ${esc(u.text)}</li>`).join("");
    const inj = (d.injections || []).map((u) => `<li>${esc(u.quote)}</li>`).join("");
    const hid = (d.hidden || []).map((u) => `<li><span class="mono small">p.${u.page}</span> ${esc(u.text)}</li>`).join("");
    return `<div class="grid g2">
      <div>
        <div class="card"><h2 style="margin-top:0">Suggestion: ${gng(g.recommendation)}</h2>
          <p class="small muted">Rules, not a score: any mandatory requirement we cannot meet, experience short of the condition or a budget under our price floor is a knock-out. Anything a person must answer or price is a condition.</p>
          <div class="decision"><b>Decision: pending.</b> Only a person decides to bid. The tool does not submit, sign or send anything.</div></div>
        <h2>Knock-outs</h2>${list(g.knockouts, "None found.")}
        <h2>Conditions: a person must answer or decide</h2>${list(g.conditions, "None.")}
      </div>
      <div>
        <h2 style="margin-top:0">Questions for the buyer</h2>${list(g.questions_for_buyer, "None: no contradictions or unclear terms found.")}
        <h2>Notes</h2>${list(g.notes, "None.")}
        <h2>Lines with obligation words not linked to any requirement</h2>
        <p class="small muted">A safety net: code lists every line with "must", "musi", "shall", "należy" and similar words that no requirement points to. A person reads them.</p>
        ${unrev ? `<ul class="list small">${unrev}</ul>` : `<p class="muted small">None.</p>`}
        <h2>Text aimed at AI tools</h2>${inj ? `<ul class="list small">${inj}</ul>` : `<p class="muted small">None found.</p>`}
        <h2>Invisible text in the PDF</h2>${hid ? `<p class="small muted">White text the reader cannot see. It is shown here and never given to the model.</p><ul class="list small">${hid}</ul>` : `<p class="muted small">None found.</p>`}
      </div></div>`;
  }

  async function priceTab(d, docId) {
    const deals = await load("data/deals.json");
    const p = d.price;
    if (!p) return `<p class="muted">No price for this tender.</p>`;
    const byRow = Object.fromEntries(deals.rows.map((r) => [Number(r.row), r]));
    const lines = p.lines.map((l, i) => {
      const st = l.status === "priced" ? (l.below_floor ? pill("partial", "under floor") : pill("comply", "priced")) : pill("expert", "a person prices it");
      const rows = l.rows.map((n, j) => {
        const r = byRow[n] || {};
        return `<tr><td class="mono">${n}</td><td class="mono">${esc(r.deal_id)}</td><td>${esc(r.closed)}</td><td>${esc(r.outcome)}</td><td>${esc(r.client_type)} · ${esc(r.sector)}</td><td class="n">${esc(r.quantity)}</td><td class="n">${fmt(Number(r.price_net))}</td><td class="n">${esc(r.hours)}</td><td class="n">${fmt(l.unit_prices[j])}</td></tr>`;
      }).join("");
      return `<tr class="pl" data-i="${i}" style="cursor:${l.rows.length ? "pointer" : "default"}"><td>${esc(l.name)}<div class="small muted">${l.rids.map((x) => esc(x.replace(/^.*-/, "#"))).join(" ")}${l.note ? ` · ${esc(l.note)}` : ""}</div></td>
        <td class="n">${fmt(l.quantity, l.quantity % 1 ? 1 : 0)} ${esc(l.unit)}</td><td class="n">${l.rows.length ? `${l.rows.length} ▸` : "0"}</td>
        <td class="n">${fmt(l.price)}</td><td class="n">${fmt(l.floor)}</td><td>${st}</td></tr>
        ${l.rows.length ? `<tr class="dealrows" data-for="${i}" hidden><td colspan="6"><div class="small muted" style="margin:.2rem 0 .4rem">Comparable deals (rows of data/deals/deals.csv). Unit price indexed to the price date; the price is their median × quantity, rounded to 100.</div>
          <div class="tablewrap"><table class="t"><thead><tr><th>Row</th><th>Deal</th><th>Closed</th><th>Outcome</th><th>Client</th><th class="n">Qty</th><th class="n">Net PLN</th><th class="n">Hours</th><th class="n">Indexed unit</th></tr></thead><tbody>${rows}</tbody></table></div></td></tr>` : ""}`;
    }).join("");
    const flags = p.flags.map((f) => `<li>${esc(f.text)}</li>`).join("");
    const gate = d.gate;
    const checks = gate.checks.map((c) => `<div class="check ${c.ok ? "ok" : "bad"}"><span class="mk">${c.ok ? "✓" : "✗"}</span><span>${esc(c.name)}${c.detail ? `<div class="small muted">${esc(c.detail)}</div>` : ""}</span></div>`).join("");
    const open = gate.open_items.map((o) => `<li><span class="t-pill">${esc(o.kind)}</span> ${esc(o.text)}</li>`).join("");
    const a = p.assumptions;
    const dl = (f, l) => `<a class="btn ghost" href="drafts/${esc(docId)}/${f}" download>${l}</a>`;
    return `<div class="grid" style="grid-template-columns:minmax(0,1.5fr) minmax(0,1fr)">
      <div>
        <div class="tablewrap"><table class="t"><thead><tr><th>Line</th><th class="n">Quantity</th><th class="n">Deals</th><th class="n">Price, PLN net</th><th class="n">Floor</th><th>Status</th></tr></thead>
          <tbody>${lines}<tr class="total"><td>Total (priced lines only)</td><td></td><td></td><td class="n">${fmt(p.total_net)}</td><td class="n">${fmt(p.floor_net)}</td><td></td></tr>
          <tr><td>Gross, VAT ${Math.round(p.vat_rate * 100)}%</td><td></td><td></td><td class="n">${fmt(p.total_gross)}</td><td></td><td></td></tr>
          <tr><td>Buyer's budget, PLN net</td><td></td><td></td><td class="n">${fmt(p.budget_net_pln)}</td><td></td><td></td></tr></tbody></table></div>
        ${flags ? `<div class="note" style="margin-top:.8rem"><b>Flags</b><ul class="list">${flags}</ul></div>` : ""}
        <h2>How the price is made</h2>
        <ul class="list small">
          <li>Comparable deal: same component, closed in the last ${esc(a.comparable.max_age_months)} months, quantity between ${a.comparable.min_ratio}× and ${a.comparable.max_ratio}× of ours. Fewer than one → no price; a person prices it.</li>
          <li>Price: median indexed unit price of those deals × our quantity. Indexation: ${esc(a.indexation)}. Price date ${esc(a.price_date)}.</li>
          <li>Floor: median hours per unit × quantity × ${esc(a.cost_rate)} × (1 + ${Math.round(a.risk_reserve * 100)}% risk reserve). Selling below it needs a person's decision.</li>
          <li>Exchange rate: ${esc(a.fx)}.</li>
        </ul>
      </div>
      <div>
        <div class="card"><h2 style="margin-top:0">Gate: checks before anyone reads the draft</h2>${checks}</div>
        <h2>Open decisions for a person</h2>${open ? `<ul class="list small">${open}</ul>` : `<p class="muted small">None.</p>`}
        <h2>Draft files</h2><p class="small muted">Prepared for review, not sent. The proposal is what the buyer would read: prices in the tender's currency, no floor, no internal notes. The internal sheet keeps the floor, the deal rows and the open questions. The CRM record has no amount while a price line is open.</p>
        <div class="btns">${dl("proposal.html", "Proposal (HTML)")}${dl("review.html", "Internal sheet (HTML)")}${dl("proposal.docx", "Proposal (DOCX)")}${dl("matrix.xlsx", "Compliance matrix (XLSX)")}${dl("matrix.csv", "Matrix (CSV)")}${dl("crm.json", "CRM record (JSON)")}</div>
      </div></div>`;
  }

  function priceWire() {
    document.querySelectorAll("tr.pl").forEach((tr) => tr.addEventListener("click", () => {
      const r = document.querySelector(`tr.dealrows[data-for="${tr.dataset.i}"]`);
      if (r) r.hidden = !r.hidden;
    }));
  }

  function factsTab(d) {
    const f = d.facts || {};
    const link = (ids) => (ids || []).map((i) => /^p\d/.test(i) ? `<span class="mono small" title="A line of the document, not a requirement">line ${esc(i)}</span>` : `<a class="mono" href="#/tender/${esc(d.doc.doc_id)}/requirements/${esc(i)}">${esc(i.replace(/^.*-/, "#"))}</a>`).join(" ");
    const row = (label, x, val) => `<tr><td>${label}</td><td>${x ? esc(val) : `<span class="muted">not stated</span>`}</td><td lang="${esc(d.doc.language)}">${x ? esc(x.as_written || "") : ""}</td><td>${x ? link(x.ids) : ""}</td></tr>`;
    const crit = (f.criteria || []).map((c) => `<tr><td>${esc(c.name)}</td><td class="n">${esc(c.weight)} ${c.unit === "percent" ? "%" : esc(c.unit)}</td><td>${link([c.id])}</td></tr>`).join("");
    const contra = (f.contradictions || []).map((c) => `<li>${esc(c.what)} ${link(c.ids)}</li>`).join("");
    const scope = (f.scope || []).map((s) => `<tr><td>${esc(s.component)}</td><td class="n">${esc(s.quantity)}</td><td lang="${esc(d.doc.language)}">${esc(s.basis)}</td><td>${link(s.ids)}</td></tr>`).join("");
    return `<div class="tablewrap"><table class="t"><thead><tr><th>Fact</th><th>Value</th><th>As written</th><th>Source</th></tr></thead><tbody>
      ${row("Submission deadline", f.deadline, f.deadline && f.deadline.date)}
      ${row("Offer validity", f.offer_validity_days, f.offer_validity_days && `${f.offer_validity_days.days} days`)}
      ${row("Bid bond (wadium)", f.wadium, f.wadium && `${fmt(f.wadium.amount)} ${f.wadium.currency || ""}`)}
      ${row("Form and signature", f.signature, f.signature && "see text")}
      ${row("Budget", f.budget, f.budget && `${fmt(f.budget.amount)} ${f.budget.currency} ${f.budget.gross ? "gross" : "net"}`)}
      ${row("Go-live", f.go_live, f.go_live && `${f.go_live.months} months`)}
      </tbody></table></div>
      <div class="grid g2" style="margin-top:1rem">
        <div><h2 style="margin-top:0">Scoring criteria</h2>${crit ? `<div class="tablewrap"><table class="t"><tbody>${crit}</tbody></table></div>` : `<p class="muted">None found.</p>`}
          <h2>Contradictions inside the tender</h2>${contra ? `<ul class="list">${contra}</ul>` : `<p class="muted small">None found.</p>`}</div>
        <div><h2 style="margin-top:0">Scope to price</h2><div class="tablewrap"><table class="t"><thead><tr><th>Component</th><th class="n">Qty</th><th>Basis</th><th></th></tr></thead><tbody>${scope}</tbody></table></div></div>
      </div>`;
  }

  // ---------- calls ----------
  async function calls(id) {
    const idx = await load("data/index.json");
    id = id || (idx.calls.find((c) => c.split === "test") || idx.calls[0]).call_id;
    const d = await load(`data/call-${id}.json`);
    const call = d.call;
    const fields = (d.result && (d.result.fields || d.result)) || {};
    const judge = d.judge || {};
    const side = Object.fromEntries(call.participants.map((p) => [p.name, p.side]));
    const picker = idx.calls.map((c) => `<a href="#/calls/${esc(c.call_id)}" class="${c.call_id === id ? "on" : ""}">${esc(c.call_id)} · ${esc(c.buyer)}<span class="split">${c.split === "test" ? "test" : "calibration"}</span></a>`).join("");
    const turns = call.turns.map((t) => `<div class="turn" data-t="${esc(t.t)}"><span class="t">${esc(t.t)}</span><div><div class="who ${side[t.speaker] === "buyer" ? "buyer" : "seller"}">${esc(t.speaker)}</div><div class="tx">${esc(t.text)}</div></div></div>`).join("");
    const fl = Object.keys(FIELD).map((k) => {
      const f = fields[k];
      if (!f) return "";
      const empty = f.status === "not_stated";
      const tr = (call.truth || {})[k];
      const jk = (judge.fields || judge)[k];
      let key = "";
      if (state.key && tr) {
        const okStatus = tr.status === f.status;
        key = `<div class="truth ${okStatus && (!jk || jk.match !== false) ? "right" : "wrong"}"><b>Answer key:</b> ${esc(tr.status.replace("_", " "))}${tr.value ? ` — ${esc(tr.value)}` : ""}</div>`;
      }
      return `<div class="field ${empty ? "empty" : ""}" data-f="${esc(k)}" tabindex="0"><div class="fh"><span class="fname">${FIELD[k]}</span>${pill(f.status, f.status.replace("_", " "))}</div>
        <p class="val">${empty ? "Not said on this call." : esc(f.value || "")}</p>
        ${f.quotes.length ? `<div class="why">${f.quotes.map((q) => `<span class="mono">${esc(q.t)}</span> “${esc(q.text)}”`).join("<br>")}</div>` : ""}
        ${f.why ? `<div class="why">${esc(f.why)}</div>` : ""}${key}</div>`;
    }).join("");
    $app.innerHTML = `<div class="picker">${picker}</div>
      <div class="thead"><div><div class="sub">${esc(call.date)} · ${esc(call.language.toUpperCase())} · ${call.participants.map((p) => `${esc(p.name)} (${esc(p.role)})`).join(", ")}</div><h1>${esc(call.buyer)}</h1><div class="sub">${esc(call.context)}</div></div>
      <label class="toggle"><input type="checkbox" id="c-key" ${state.key ? "checked" : ""}> compare with the answer key</label></div>
      <p class="small muted">Qualification fields from the transcript. Each filled field quotes what the buyer said; code checks every quote against the transcript. "Not said" is a valid answer: guessing a budget nobody named would be worse.</p>
      <div class="callbench"><div class="transcript" id="tr">${turns}</div><div id="fields">${fl}</div></div>`;
    document.getElementById("c-key").addEventListener("change", (e) => { state.key = e.target.checked; calls(id); });
    const $tr = document.getElementById("tr");
    document.querySelectorAll(".field").forEach((el) => {
      const go = () => {
        document.querySelectorAll(".field").forEach((x) => x.classList.toggle("on", x === el));
        $tr.querySelectorAll(".turn").forEach((x) => { x.classList.remove("on"); x.querySelector(".tx").innerHTML = esc(call.turns.find((t) => t.t === x.dataset.t).text); });
        const f = fields[el.dataset.f];
        let first = null;
        (f.quotes || []).forEach((q) => {
          const t = $tr.querySelector(`.turn[data-t="${CSS.escape(q.t)}"]`);
          if (!t) return;
          t.classList.add("on");
          const tx = t.querySelector(".tx");
          tx.innerHTML = tx.innerHTML.replace(esc(q.text), `<mark>${esc(q.text)}</mark>`);
          first ||= t;
        });
        if (first) $tr.scrollTo({ top: first.offsetTop - 60, behavior: "smooth" });
      };
      el.addEventListener("click", go);
      el.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
    });
  }

  // ---------- quality ----------
  async function quality() {
    const q = await load("data/quality.json");
    const sec = (s) => `<h2>${esc(s.title)}</h2>${s.intro ? `<p class="muted small prose">${esc(s.intro)}</p>` : ""}
      <div class="tablewrap"><table class="t"><thead><tr>${s.columns.map((c, i) => `<th class="${i ? "n" : ""}">${esc(c)}</th>`).join("")}</tr></thead>
      <tbody>${s.rows.map((r) => `<tr>${r.map((c, i) => `<td class="${i ? "n" : ""}">${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
      ${(s.notes || []).length ? `<ul class="list small muted">${s.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}`;
    $app.innerHTML = `<div class="prose"><h1>How it was tested</h1>
      <p>${esc(q.summary)}</p></div>
      <div class="grid g4" style="margin:1rem 0">${(q.headline || []).map((k) => `<div class="card kpi"><b>${esc(k.value)}</b><span>${esc(k.label)}</span>${k.note ? `<small>${esc(k.note)}</small>` : ""}</div>`).join("")}</div>
      ${(q.sections || []).map(sec).join("")}
      ${(q.changes || []).length ? `<h2>Changes made after looking at results</h2><ul class="list prose">${q.changes.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>` : ""}`;
  }

  // ---------- calculator ----------
  async function calculator() {
    const q = await load("data/quality.json").catch(() => ({}));
    const cost = (q.cost_per_tender_usd ?? 1.5);
    const fields = [
      ["tenders", "Tenders answered per month", 4, "Your number."],
      ["first", "Hours a bid team spends on the first pass per tender (read, matrix, first answers)", 24, "Example. Measure it on your last five bids."],
      ["review", "Hours to review the copilot's draft per tender", 8, "Example. The honest number comes from a pilot: every answer still gets read."],
      ["rate", "Cost of one bid-team hour, PLN", 168, "Example, the same blended rate the demo's price floor uses."],
      ["model", "Model cost per tender, USD", cost, "Measured in the test run of this demo (list prices checked 14.12.2026)."],
      ["fx", "PLN per USD", 4.0, "Example rate."],
    ];
    $app.innerHTML = `<div class="prose"><h1>Is it worth it for your team?</h1>
      <p class="muted">A rough calculator. Every number on the left is yours to change; only the model cost comes from a measurement. It counts hours, not wins: the tool was not tested on real bids, so it makes no promise about win rates.</p></div>
      <div class="calc"><div class="card">${fields.map(([k, l, v, n]) => `<label for="k-${k}">${esc(l)}<input id="k-${k}" type="number" min="0" step="any" value="${v}"></label><div class="src-note">${esc(n)}</div>`).join("")}</div>
      <div class="card" id="calc-out" aria-live="polite"></div></div>`;
    const val = (k) => Math.max(0, Number(document.getElementById(`k-${k}`).value) || 0);
    const calc = () => {
      const t = val("tenders"), saved = Math.max(0, val("first") - val("review")) * t;
      const money = saved * val("rate"), model = val("model") * val("fx") * t;
      document.getElementById("calc-out").innerHTML = `<div class="kpi"><span>Bid-team hours freed per month</span><b class="big">${fmt(saved, 1)} h</b></div>
        <div class="kpi" style="margin-top:.8rem"><span>Their cost, PLN per month</span><b>${fmt(money)}</b></div>
        <div class="kpi" style="margin-top:.8rem"><span>Model cost, PLN per month</span><b>${fmt(model, 0)}</b></div>
        <div class="kpi" style="margin-top:.8rem"><span>Difference, PLN per month</span><b>${fmt(money - model)}</b></div>
        <p class="small muted" style="margin-top:1rem">Not included: setting up and keeping the knowledge base current (the answers are only as good as it is), the price-deal table, and the time a person spends on the questions the tool sends them.</p>`;
    };
    document.querySelectorAll(".calc input").forEach((i) => i.addEventListener("input", calc));
    calc();
  }

  // ---------- about ----------
  async function about() {
    const idx = await load("data/index.json");
    const m = idx.meta || {};
    $app.innerHTML = `<div class="prose"><h1>About this demo</h1>
      <p><b>Demo scenario: fictional company, synthetic data.</b> ${esc(m.company || "The bidder")} is a fictional Polish IT integrator. The buyers, tenders, past deals, knowledge-base entries, people and calls are invented and written for this demo. Any match with a real organisation or person is accidental.</p>
      <p>This is a portfolio project. It is not legal advice and not a product in use.</p>
      <h2>Dates and sources</h2><ul class="list">${(m.checks || []).map((c) => `<li>${esc(c)}</li>`).join("")}</ul>
      <h2>What runs where</h2>
      <ul class="list"><li>The page you are looking at is static: it shows saved results and calls nothing.</li>
        <li>The pipeline in the repository can re-run every step without a key (it replays the saved model answers and checks they match) or live with a Claude API key or the Claude Code CLI.</li></ul>
      <h2>How this was built</h2><p>Built with the help of AI (Claude Code). I set the goals, designed the bid process, the pricing rules and the checks, and reviewed and tested the results.</p>
      <p><a href="https://github.com/barinov-web/presales-copilot">Source code, data generator and test results on GitHub</a></p></div>`;
  }

  // kb entries are needed by requirement cards; load once
  load("data/kb.json").then((k) => { cache.kbData = k; }).catch(() => {});
  route();
})();
