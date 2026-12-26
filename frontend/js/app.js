async function load() {
  const r = await fetch("/api/claims"),
    d = await r.json(),
    cs = d.claims || [];
  document.querySelector("#total").textContent = cs.length;
  document.querySelector("#ready").textContent = cs.filter(
    (x) => x.status === "ready",
  ).length;
  document.querySelector("#pending").textContent = cs.filter(
    (x) => x.status !== "ready",
  ).length;
  document.querySelector("#recent").innerHTML = table(cs.slice(0, 8));
}
function table(cs) {
  return `<table class="table"><thead><tr><th>CLAIM ID</th><th>POLICY NUMBER</th><th>STATUS</th><th>DECISION</th><th>PAYABLE</th></tr></thead><tbody>${cs.map((c) => `<tr><td><a href="/claims.html?id=${c.claim_id}">${c.claim_id}</a></td><td>${c.policy_number}</td><td><span class="pill ${c.status}">${c.status}</span></td><td>${c.decision || "—"}</td><td>${c.payable_amount == null ? "—" : "₹ " + Number(c.payable_amount).toLocaleString("en-IN")}</td></tr>`).join("")}</tbody></table>`;
}
load();
