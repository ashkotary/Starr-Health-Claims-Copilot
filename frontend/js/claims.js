let all = [];
async function init() {
  let r = await fetch("/api/claims");
  all = (await r.json()).claims || [];
  render(all);
  document
    .querySelector("#search")
    .addEventListener("input", (e) =>
      render(
        all.filter((c) =>
          (c.claim_id + c.policy_number)
            .toLowerCase()
            .includes(e.target.value.toLowerCase()),
        ),
      ),
    );
  let id = new URLSearchParams(location.search).get("id");
  if (id) openClaim(id);
}
function render(cs) {
  document.querySelector("#claims").innerHTML =
    `<table class="table"><thead><tr><th>CLAIM</th><th>POLICY</th><th>STATUS</th><th>DECISION</th><th>PAYABLE</th><th>GOLD EXPECTED</th><th></th></tr></thead><tbody>${cs.map((c) => `<tr><td><b>${c.claim_id}</b></td><td>${c.policy_number}</td><td><span class="pill ${c.status}">${c.status}</span></td><td>${c.decision || "—"}</td><td>${c.payable_amount == null ? "—" : "₹ " + Number(c.payable_amount).toLocaleString("en-IN")}</td><td>${c.gold_decision ? `${c.gold_decision} · ₹ ${Number(c.gold_payable_amount).toLocaleString("en-IN")}` : "—"}</td><td><button onclick="openClaim('${c.claim_id}')">Review →</button></td></tr>`).join("")}</tbody></table>`;
}
async function openClaim(id) {
  let r = await fetch("/api/claims/" + id);
  if (!r.ok) return alert("Claim details unavailable");
  let c = await r.json(),
    e = c.extracted || {},
    res = c.result || {};
  document.querySelector("#detail").hidden = false;
  document.querySelector("#claimTitle").textContent =
    id + " · " + c.policy_number;
  document.querySelector("#status").textContent = c.status;
  let fields = res.fields || e;
  // Own value first; otherwise the gold-set value, clearly labelled.
  const gold = c.gold_reference || {};
  const pick = (own, ref, format = (v) => v) =>
    own != null && own !== ""
      ? format(own)
      : ref != null && ref !== ""
        ? `${format(ref)} <small>(gold set)</small>`
        : "Not extracted";
  const money = (n) => "₹ " + Number(n).toLocaleString("en-IN");
  document.querySelector("#claimBody").innerHTML = `<div class="fieldgrid">${[
    ["Patient", pick(fields.patient_name, gold.patient_name)],
    ["Admission", pick(fields.admission_date, gold.admission_date)],
    ["Discharge", pick(fields.discharge_date, gold.discharge_date)],
    ["Diagnosis", pick(fields.diagnosis, gold.diagnosis)],
    ["Total billed", pick(fields.total_billed, gold.total_billed, money)],
    ["Decision", pick(res.decision, gold.decision)],
  ]
    .map(
      ([k, v]) =>
        `<div class="field"><label>${k}</label><b>${v}</b></div>`,
    )
    .join(
      "",
    )}</div><div class="reason"><b>Payable amount: ${pick(res.payable_amount, gold.payable_amount, money)}</b><p>${pick(res.reason, gold.reason)}</p><small>Policy clauses: ${pick(res.policy_clauses?.length ? res.policy_clauses : null, gold.policy_clauses, (a) => a.join(", "))}</small></div>${renderLLM(c.llm_reasoning)}${c.gold_reference ? `<div class="reason"><b>Gold-set expected result · ${c.gold_reference.claim_id}</b><p>Decision: <strong>${c.gold_reference.decision}</strong> · Expected payable: ₹ ${Number(c.gold_reference.payable_amount || 0).toLocaleString("en-IN")}</p><small>${c.gold_reference.reason || ""} · Source: gold_set_20.json</small></div>` : ""}<h3>Source documents</h3>${(c.documents || []).map((d) => `<div class="doc"><span>${d.filename} · ${d.classification}</span><span>${d.duplicate ? "Duplicate detected" : "Page " + d.page}</span></div>`).join("") || '<p class="muted">No processed documents yet.</p>'}<div class="decisionform"><input id="amount" type="number" step=".01" placeholder="Payable amount" value="${res.payable_amount ?? ""}"><input id="reason" placeholder="Officer reason"><select id="decision"><option>approve</option><option>partial</option><option>reject</option><option>query</option></select><button onclick="saveDecision('${id}')">Save override</button><button type="button" onclick="submitToCore('${id}')">Submit decision to SOAP core</button><button type="button" onclick="checkCoreStatus('${id}')">Check core status</button></div>`;
  document.querySelector("#decision").value = res.decision || "query";
}
async function saveDecision(id) {
  let body = {
    decision: document.querySelector("#decision").value,
    payable_amount: Number(document.querySelector("#amount").value),
    reason: document.querySelector("#reason").value,
  };
  let r = await fetch(`/api/claims/${id}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (r.ok) {
    alert("Officer override recorded in audit trail");
    openClaim(id);
    init();
  } else alert("Unable to save decision");
}
init();

async function submitToCore(id) {
  if (!confirm("Submit the current decision to the Starr SOAP core?")) return;
  let r = await fetch(`/api/claims/${id}/submit`, { method: "POST" }),
    d = await r.json();
  if (r.ok) alert("Core submission: " + (d.status || "submitted"));
  else alert(d.detail || "Core submission failed");
}
async function checkCoreStatus(id) {
  let r = await fetch(`/api/claims/${id}/core-status`),
    d = await r.json();
  if (r.ok) alert("Core status: " + JSON.stringify(d));
  else alert(d.detail || "Core status lookup failed");
}

function renderLLM(x) {
  if (!x)
    return '<div class="reason"><b>LLM policy reasoning</b><p>Not generated yet. Configure LLM_ENABLED and process or refresh this claim.</p></div>';
  let citations = (x.citations || [])
    .map(
      (c) =>
        `<li>${c.source || c.filename || "Source"} · page ${c.page || "—"}: ${c.excerpt || ""}</li>`,
    )
    .join("");
  let gaps = (x.evidence_gaps || []).map((g) => `<li>${g}</li>`).join("");
  return `<div class="reason"><b>LLM policy reasoning · ${x.status || "unknown"}</b><p>${x.summary || "No explanation available."}</p>${x.clause_analysis?.length ? `<ul>${x.clause_analysis.map((a) => `<li>${a.clause || a.title || "Policy clause"}: ${a.analysis || a.explanation || ""}</li>`).join("")}</ul>` : ""}<b>Evidence citations</b><ul>${citations || "<li>No validated citations returned.</li>"}</ul><b>Evidence gaps</b><ul>${gaps || "<li>None reported.</li>"}</ul></div>`;
}