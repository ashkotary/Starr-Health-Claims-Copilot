fetch("/api/audit")
  .then((r) => r.json())
  .then((d) => {
    let es = d.events || [];
    document.querySelector("#events").innerHTML = es.length
      ? `<table class="table"><thead><tr><th>TIME</th><th>CLAIM</th><th>EVENT</th><th>DETAIL</th></tr></thead><tbody>${es
          .reverse()
          .map(
            (e) =>
              `<tr><td>${new Date(e.timestamp).toLocaleString()}</td><td>${e.claim_id}</td><td>${e.event}</td><td><code>${JSON.stringify(e.payload).slice(0, 180)}</code></td></tr>`,
          )
          .join("")}</tbody></table>`
      : "No audit events recorded yet.";
  });
