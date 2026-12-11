const form = document.querySelector("form");
const feedback = document.querySelector("#feedback");
const network = document.querySelector("#network");
const historyKey = "coffee-packing-orders-v1";
let jobs = [];
try { jobs = JSON.parse(localStorage.getItem(historyKey)) || []; } catch { /* Start a fresh list. */ }

function render() {
  const list = document.createDocumentFragment();
  for (const job of jobs) {
    const row = document.querySelector("#row").content.cloneNode(true);
    row.querySelector(".item").textContent = job.bags + (job.bags === 1 ? " bag" : " bags") + " · " + job.roast + " roast";
    row.querySelector(".id").textContent = job.id;
    const badge = row.querySelector(".status");
    badge.textContent = job.status;
    badge.dataset.state = job.status;
    row.querySelector(".detail").textContent = job.slip || job.error || "";
    list.append(row);
  }
  document.querySelector("#jobs").replaceChildren(list);
  document.querySelector("#empty").hidden = jobs.length > 0;
  try { localStorage.setItem(historyKey, JSON.stringify(jobs)); } catch { /* Polling still works. */ }
}

async function post(order) {
  const start = performance.now();
  const response = await fetch("/api/jobs", {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(order),
  });
  if (response.status !== 202) throw new Error("HTTP " + response.status);
  const job = await response.json();
  jobs.unshift({...order, ...job});
  return Math.round(performance.now() - start);
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  const count = Number(event.submitter?.value || 1);
  const order = {roast: form.querySelector("#roast").value, bags: form.querySelector("#bags").valueAsNumber};
  const buttons = form.querySelectorAll("button");
  buttons.forEach(button => button.disabled = true);
  try {
    const results = await Promise.allSettled(Array.from({length: count}, () => post(order)));
    const times = results.filter(r => r.status === "fulfilled").map(r => r.value);
    const failures = results.filter(r => r.status === "rejected");
    feedback.textContent = times.length ? "HTTP 202 · " + times.length + " accepted · " + Math.max(...times) + " ms" : "";
    if (failures.length) feedback.textContent += " " + failures.length + " submission(s) failed. " + failures[0].reason.message;
    render();
  } finally {
    buttons.forEach(button => button.disabled = false);
  }
});

async function poll() {
  const active = jobs.filter(job => ["queued", "processing"].includes(job.status));
  const results = await Promise.allSettled(active.map(async job => {
    const response = await fetch(job.status_url, {cache: "no-store"});
    if (response.status === 404) {
      Object.assign(job, {status: "unavailable", error: "Order no longer in this status store."});
      return;
    }
    if (!response.ok) throw new Error();
    Object.assign(job, await response.json());
  }));
  network.textContent = results.some(r => r.status === "rejected") ? "Status lookup interrupted. Retrying…" : "";
  if (active.length) render();
  setTimeout(poll, 500);
}
render();
poll();
