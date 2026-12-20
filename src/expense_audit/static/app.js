"use strict";

const $ = (s) => document.querySelector(s);
const STAMP = { approve: "APPROVED", adjust: "ADJUSTED", flag: "FLAGGED", reject: "REJECTED" };
const COLORS = { payable: "#2f6b4a", cut: "#d4b064", held: "#5b6f86", rejected: "#a3302a" };
const CATEGORY = {
  meal: "Meal", client_meal: "Client meal", hotel: "Hotel", flight: "Flight", train: "Train",
  taxi: "Taxi", supplies: "Supplies", software: "Software", other: "Other",
};
const eur = (n) => "EUR " + Number(n).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

let current = { title: "", lines: [] };

function status(msg, isError = false) {
  const el = $("#status");
  el.textContent = msg;
  el.classList.toggle("error", isError);
}

// ---------------------------------------------------------------- policy

function inline(s) {
  return esc(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
}

function renderPolicy(md) {
  const out = [];
  const lines = md.split("\n");
  let i = 0;
  let open = null; // clause id whose wrapper is open
  const close = () => { if (open) { out.push("</div>"); open = null; } };
  while (i < lines.length) {
    const line = lines[i];
    let m;
    if ((m = line.match(/^### (\d+\.\d+) (.+)$/))) {
      close();
      open = m[1];
      out.push(`<div class="clause" id="clause-${m[1].replace(".", "-")}"><h3><span class="n">${m[1]}</span>${inline(m[2])}</h3>`);
    } else if ((m = line.match(/^## (.+)$/))) {
      close();
      out.push(`<h3>${inline(m[1])}</h3>`);
    } else if (line.startsWith("# ")) {
      // the sheet already has a title
    } else if (line.startsWith("|")) {
      const rows = [];
      while (i < lines.length && lines[i].startsWith("|")) {
        if (!/^\|\s*-/.test(lines[i])) rows.push(lines[i].split("|").slice(1, -1).map((c) => c.trim()));
        i++;
      }
      out.push("<table>" + rows.map((r, k) => "<tr>" + r.map((c) => (k ? `<td>${inline(c)}</td>` : `<th>${inline(c)}</th>`)).join("") + "</tr>").join("") + "</table>");
      continue;
    } else if (line.startsWith("- ")) {
      const items = [];
      while (i < lines.length && lines[i].startsWith("- ")) items.push(`<li>${inline(lines[i].slice(2))}</li>`), i++;
      out.push(`<ul>${items.join("")}</ul>`);
      continue;
    } else if (line.trim()) {
      out.push(`<p>${inline(line)}</p>`);
    }
    i++;
  }
  close();
  $("#policy").innerHTML = out.join("");
}

function showClause(id) {
  const el = document.getElementById("clause-" + id.replace(".", "-"));
  if (!el) return;
  el.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "nearest" });
  el.classList.add("lit");
  setTimeout(() => el.classList.remove("lit"), 1800);
}

// ---------------------------------------------------------------- report

function describe(line) {
  const bits = [];
  if (line.description) bits.push(line.description);
  if (line.city) bits.push(line.city);
  if (line.currency && line.currency !== "EUR") bits.push(`${Number(line.amount).toFixed(2)} ${line.currency}`);
  return bits.join(" · ");
}

function payableCell(r) {
  if (r.decision === "flag") return `${eur(r.payable_eur)}<span class="hold">on hold</span>`;
  const struck = r.payable_eur < r.claimed_eur ? `<span class="cut">${eur(r.claimed_eur)}</span>` : "";
  return struck + eur(r.payable_eur);
}

function renderLines(lines, results) {
  const byId = new Map((results || []).map((r) => [r.line_id, r]));
  const body = $("#lines tbody");
  body.innerHTML = "";
  for (const line of lines) {
    const r = byId.get(line.id);
    const claimed = line.amount_eur ?? (line.currency && line.currency !== "EUR" && line.fx_rate ? line.amount * line.fx_rate : line.amount);
    const tr = document.createElement("tr");
    tr.className = "row";
    tr.innerHTML = `
      <td class="lid">${esc(line.id)}</td>
      <td class="what"><strong>${esc(line.merchant)}</strong><span>${esc(line.date)}${describe(line) ? " · " + esc(describe(line)) : ""}</span></td>
      <td class="cat">${esc(CATEGORY[line.category] || line.category)}</td>
      <td class="num">${eur(r ? r.claimed_eur : claimed)}</td>
      <td class="dec">${r ? `<span class="stamp ${r.decision}">${STAMP[r.decision]}</span>` : ""}</td>
      <td class="num">${r ? payableCell(r) : ""}</td>`;
    body.appendChild(tr);
    if (!r) continue;

    const detail = document.createElement("tr");
    detail.className = "detail";
    detail.hidden = true;
    const id = "d-" + line.id.replace(/[^\w-]/g, "_");
    detail.id = id;
    detail.innerHTML = `<td colspan="6">${
      r.findings.length
        ? r.findings.map((f) => `
          <div class="finding">
            <button class="clause-ref" type="button" data-clause="${esc(f.rule)}" aria-label="Show clause ${esc(f.rule)} in the policy">${esc(f.rule)}</button>
            <div>
              <div class="head"><b>${esc(f.title)}</b><span class="stamp ${f.outcome}">${STAMP[f.outcome]}</span>${f.source !== "rule" ? `<span class="src">${esc(f.source)}</span>` : ""}</div>
              <p>${esc(f.message)}</p>
              <blockquote>${esc(f.clause_text.replace(/\|[^\n]*\|/g, "").replace(/\n{2,}/g, "\n").trim())}</blockquote>
            </div>
          </div>`).join("")
        : `<p class="clean">Every clause passed. Paid in full.</p>`
    }</td>`;
    body.appendChild(detail);

    tr.tabIndex = 0;
    tr.setAttribute("aria-expanded", "false");
    tr.setAttribute("aria-controls", id);
    const toggle = () => {
      detail.hidden = !detail.hidden;
      tr.setAttribute("aria-expanded", String(!detail.hidden));
    };
    tr.addEventListener("click", toggle);
    tr.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(); } });
  }
}

function renderSummary(s, judge) {
  const parts = [
    ["Payable now", s.payable_eur, COLORS.payable],
    ["Cut to policy limits", s.cut_eur, COLORS.cut],
    ["Held for a reviewer", s.held_eur, COLORS.held],
    ["Rejected", s.rejected_eur, COLORS.rejected],
  ];
  $("#sum-sub").textContent = `${s.lines} lines · ${s.counts.approve} approved, ${s.counts.adjust} adjusted, ${s.counts.flag} flagged, ${s.counts.reject} rejected`;
  $("#bar").innerHTML = parts
    .filter((p) => p[1] > 0)
    .map((p) => `<span style="width:${(100 * p[1]) / s.claimed_eur}%;background:${p[2]}" title="${esc(p[0])}: ${eur(p[1])}"></span>`)
    .join("");
  $("#bar").setAttribute("aria-label", parts.map((p) => `${p[0]} ${eur(p[1])}`).join(", "));
  $("#totals").innerHTML =
    parts.map((p) => `<dt><span class="swatch" style="background:${p[2]}"></span>${p[0]}</dt><dd>${eur(p[1])}</dd>`).join("") +
    `<div class="total" style="display:contents"><dt>Claimed</dt><dd>${eur(s.claimed_eur)}</dd></div>`;
  const pct = s.claimed_eur ? Math.round((100 * s.payable_eur) / s.claimed_eur) : 0;
  $("#margin-note").textContent = `${pct}% paid straight away · judge: ${judge === "llm" ? "local model" : "offline rules"}`;
}

async function runAudit() {
  if (!current.lines.length) return status("No lines to audit.", true);
  const judge = $("#judge").value;
  status(judge === "llm" ? "Asking the local model, this can take a while…" : "Auditing…");
  $("#run").disabled = true;
  try {
    const res = await fetch("/api/audit", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ lines: current.lines, judge }),
    });
    const body = await res.json();
    if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail).slice(0, 400));
    const table = $("#lines");
    table.classList.remove("stamped");
    renderLines(current.lines, body.results);
    void table.offsetWidth;
    table.classList.add("stamped");
    renderSummary(body.summary, body.judge);
    const fellBack = body.results.some((r) => r.findings.some((f) => f.message.includes("model unavailable")));
    status(fellBack ? "No local model answered, so the offline rules were used. See the README to start one." : "Audited. Click a line to see the clauses behind its decision.");
  } catch (err) {
    status("Could not audit: " + err.message, true);
  } finally {
    $("#run").disabled = false;
  }
}

function setReport(title, lines) {
  current = { title, lines };
  $("#report-sub").textContent = `${title} · ${lines.length} lines`;
  renderLines(lines, null);
}

async function loadSample() {
  const res = await fetch("/api/sample");
  const body = await res.json();
  setReport(body.title, body.lines);
}

async function uploadCsv(file) {
  status("Reading " + file.name + "…");
  const text = await file.text();
  const res = await fetch("/api/audit.csv?judge=" + encodeURIComponent($("#judge").value), {
    method: "POST", headers: { "content-type": "text/csv" }, body: text,
  });
  const body = await res.json();
  if (!res.ok) return status(typeof body.detail === "string" ? body.detail : "Could not read that CSV.", true);
  // Re-read the lines locally so the table shows what was sent.
  const lines = parseCsvForTable(text);
  setReport(file.name, lines);
  renderLines(lines, body.results);
  $("#lines").classList.add("stamped");
  renderSummary(body.summary, body.judge);
  status("Audited " + file.name + ". Click a line to see the clauses behind its decision.");
}

function parseCsvForTable(text) {
  const rows = [];
  let row = [], cell = "", q = false;
  text = text.replace(/^\ufeff/, "");
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) {
      if (c === '"' && text[i + 1] === '"') { cell += '"'; i++; } else if (c === '"') q = false; else cell += c;
    } else if (c === '"') q = true;
    else if (c === ",") { row.push(cell); cell = ""; }
    else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(cell); rows.push(row); row = []; cell = ""; }
    else cell += c;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  const [head, ...data] = rows.filter((r) => r.some((c) => c.trim()));
  return data.map((r) => {
    const o = {};
    head.forEach((h, k) => { if (r[k] !== undefined && r[k] !== "") o[h.trim()] = r[k].trim(); });
    ["amount", "amount_eur", "fx_rate"].forEach((k) => { if (o[k]) o[k] = Number(o[k]); });
    return o;
  });
}

// ---------------------------------------------------------------- wiring

document.addEventListener("click", (e) => {
  const btn = e.target.closest(".clause-ref");
  if (btn) { e.stopPropagation(); showClause(btn.dataset.clause); }
});
$("#run").addEventListener("click", runAudit);
$("#load-sample").addEventListener("click", async () => { await loadSample(); await runAudit(); });
$("#upload-btn").addEventListener("click", () => $("#upload").click());
$("#upload").addEventListener("change", (e) => { const f = e.target.files[0]; if (f) uploadCsv(f).catch((err) => status(err.message, true)); e.target.value = ""; });
$("#paste-btn").addEventListener("click", () => {
  $("#paste-text").value = JSON.stringify({ lines: current.lines.slice(0, 2) }, null, 2);
  $("#paste-dialog").showModal();
});
$("#paste-cancel").addEventListener("click", () => $("#paste-dialog").close());
$("#paste-ok").addEventListener("click", async () => {
  try {
    const data = JSON.parse($("#paste-text").value);
    const lines = Array.isArray(data) ? data : data.lines;
    if (!Array.isArray(lines) || !lines.length) throw new Error("expected a list of lines");
    $("#paste-dialog").close();
    setReport("Pasted lines", lines);
    await runAudit();
  } catch (err) {
    status("That JSON could not be read: " + err.message, true);
    $("#paste-dialog").close();
  }
});

(async function init() {
  try {
    const pol = await (await fetch("/api/policy")).json();
    $("#pol-sub").textContent = `${pol.company} (fictional) · version ${pol.version}`;
    renderPolicy(pol.markdown);
    await loadSample();
    await runAudit();
  } catch (err) {
    status("The local API is not answering: " + err.message, true);
  }
})();
