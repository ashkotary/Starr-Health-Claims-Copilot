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
    `<table class="table"><thead><tr><th>CLAIM</th><th>POLICY</th><th>STATUS</th><th>TYPE</th><th>DECISION</th><th>PAYABLE</th><th>GOLD EXPECTED</th><th></th></tr></thead><tbody>${cs.map((c) => `<tr><td><b>${c.claim_id}</b></td><td>${c.policy_number}</td><td><span class="pill ${c.status}">${c.status}</span></td><td>${c.claim_type || "—"}</td><td>${c.decision || "—"}</td><td>${c.payable_amount == null ? "—" : "₹ " + Number(c.payable_amount).toLocaleString("en-IN")}</td><td>${c.gold_decision ? `${c.gold_decision} · ₹ ${Number(c.gold_payable_amount).toLocaleString("en-IN")}` : "—"}</td><td><button onclick="openClaim('${c.claim_id}')">Review →</button></td></tr>`).join("")}</tbody></table>`;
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
    ["Claim type", res.claim_type ?? "Not available"],
    ["Rules version", res.rules_version ?? "Not available"],
    [
      "Hospital network",
      c.hospital_network === true
        ? "In network"
        : c.hospital_network === false
          ? "Non-network"
          : "Unknown",
    ],
    ["Decision", pick(res.decision, gold.decision)],
  ]
    .map(
      ([k, v]) =>
        `<div class="field"><label>${k}</label><b>${v}</b></div>`,
    )
    .join(
      "",
    )}</div><div class="decisionform"><label for="hospitalNetwork">Hospital network status</label><select id="hospitalNetwork"><option value="">Unknown — officer must confirm</option><option value="true">In network</option><option value="false">Non-network</option></select><button type="button" onclick="saveNetworkStatus('${id}')">Save network status & recalculate</button></div><div class="reason"><b>Payable amount: ${pick(res.payable_amount, gold.payable_amount, money)}</b><p>${pick(res.reason, gold.reason)}</p><small>Policy clauses: ${pick(res.policy_clauses?.length ? res.policy_clauses : null, gold.policy_clauses, (a) => a.join(", "))}</small></div>${renderLLMReasoning(c.llm_reasoning, id)}${c.gold_reference ? `<div class="reason"><b>Gold-set expected result · ${c.gold_reference.claim_id}</b><p>Decision: <strong>${c.gold_reference.decision}</strong> · Expected payable: ₹ ${Number(c.gold_reference.payable_amount || 0).toLocaleString("en-IN")}</p><small>${c.gold_reference.reason || ""} · Source: gold_set_20.json</small></div>` : ""}<h3>Source documents</h3>${(c.documents || []).map((d) => `<div class="doc"><span>${d.filename} · ${d.classification}</span><span>${d.duplicate ? "Duplicate detected" : "Page " + d.page}</span></div>`).join("") || '<p class="muted">No processed documents yet.</p>'}<div class="decisionform"><input id="amount" type="number" step=".01" placeholder="Payable amount" value="${res.payable_amount ?? ""}"><input id="reason" placeholder="Officer reason"><select id="decision"><option>approve</option><option>partial</option><option>reject</option><option>query</option></select><button onclick="saveDecision('${id}')">Save override</button><button type="button" onclick="submitToCore('${id}')">Submit decision to SOAP core</button><button type="button" onclick="checkCoreStatus('${id}')">Check core status</button></div>`;
  document.querySelector("#decision").value = res.decision || "query";
  document.querySelector("#hospitalNetwork").value =
    c.hospital_network === true
      ? "true"
      : c.hospital_network === false
        ? "false"
        : "";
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

async function saveNetworkStatus(id) {
  const raw = document.querySelector("#hospitalNetwork").value;
  const network = raw === "" ? null : raw === "true";
  const r = await fetch(`/api/claims/${id}/network-status`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ network }),
  });
  if (r.ok) {
    alert("Hospital network status saved; decision recalculated");
    openClaim(id);
    init();
  } else alert("Unable to save hospital network status");
}

function escapeLLM(value) {
  return String(value ?? "").replace(
    /[&<>"']/g,
    (ch) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        ch
      ],
  );
}
function renderLLMReasoning(llm, id) {
  if (!llm)
    return `<section class="reason"><b>LLM policy reasoning</b><p class="muted">Not run yet.</p><button type="button" onclick="refreshLLMReasoning('${id}')">Run LLM reasoning</button></section>`;
  const clauses = (llm.clause_analysis || [])
    .map(
      (x) =>
        `<div class="doc"><b>${escapeLLM(x.clause)}</b><p>${escapeLLM(x.explanation)}</p><small>${escapeLLM(x.applicability)}</small>${(x.citations || []).map((c) => `<p class="muted">Citation: ${escapeLLM(c.source)}, page ${escapeLLM(c.page)} · ${escapeLLM(c.quote)}</p>`).join("")}</div>`,
    )
    .join("");
  const gaps = (llm.evidence_gaps || [])
    .map((x) => `<li>${escapeLLM(x)}</li>`)
    .join("");
  const questions = (llm.officer_questions || [])
    .map((x) => `<li>${escapeLLM(x)}</li>`)
    .join("");
  return `<section class="reason"><b>LLM policy reasoning · ${escapeLLM(llm.status || "unknown")}</b><p>${escapeLLM(llm.summary || "No explanation returned.")}</p>${clauses || '<p class="muted">No clause analysis available.</p>'}${gaps ? `<b>Evidence gaps</b><ul>${gaps}</ul>` : ""}${questions ? `<b>Questions for officer</b><ul>${questions}</ul>` : ""}<small>${escapeLLM(llm.disclaimer || "LLM explanation only; deterministic Python result remains authoritative.")}</small><p><button type="button" onclick="refreshLLMReasoning('${id}')">Refresh LLM reasoning</button></p></section>`;
}
async function refreshLLMReasoning(id) {
  const buttonMessage =
    "LLM reasoning is being generated. This may take a few seconds.";
  alert(buttonMessage);
  const r = await fetch(`/api/claims/${id}/llm-reasoning`, { method: "POST" });
  const data = await r.json();
  if (!r.ok) {
    alert(data.detail || "LLM reasoning failed");
    return;
  }
  openClaim(id);
}