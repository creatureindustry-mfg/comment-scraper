const API = "";
let pollTimer = null;

async function api(path, opts = {}) {
  const headers = opts.headers || {};
  headers["Content-Type"] = "application/json";
  const res = await fetch(API + path, { ...opts, headers });
  if (!res.ok) {
    let msg = "Request failed";
    try {
      const body = await res.json();
      msg = body.detail || msg;
    } catch (e) {}
    throw new Error(msg);
  }
  return res.json();
}

document.getElementById("submit-btn").onclick = async () => {
  const raw = document.getElementById("urls-input").value;
  const urls = raw.split("\n").map((s) => s.trim()).filter(Boolean);
  const errEl = document.getElementById("submit-error");
  errEl.textContent = "";
  if (urls.length === 0) {
    errEl.textContent = "Paste at least one URL.";
    return;
  }
  try {
    await api("/api/jobs", { method: "POST", body: JSON.stringify({ urls }) });
    document.getElementById("urls-input").value = "";
    loadJobs();
  } catch (e) {
    errEl.textContent = e.message;
  }
};

function badge(status) {
  return `<span class="badge ${status}">${status}</span>`;
}

function renderJobs(jobs) {
  const container = document.getElementById("jobs-list");
  if (jobs.length === 0) {
    container.innerHTML = '<div class="empty">No jobs yet — paste some links above to get started.</div>';
    return;
  }
  container.innerHTML = jobs
    .map((job) => {
      const pct = job.total_urls ? Math.round((job.completed_urls / job.total_urls) * 100) : 0;
      const items = job.items
        .map(
          (it) => `
        <div class="item-row">
          <span class="item-url" title="${it.url}">${it.platform.toUpperCase()} — ${it.url}</span>
          <span class="item-meta">${it.status === "done" ? it.comment_count + " comments" : it.status === "error" ? (it.error || "error") : it.status}</span>
        </div>`
        )
        .join("");
      return `
      <div class="card job">
        <div class="job-head">
          <div>Job #${job.id} ${badge(job.status)}</div>
          <div>
            ${job.status === "done" ? `<button onclick="downloadJob(${job.id})">Download CSV</button>` : ""}
          </div>
        </div>
        <div class="progress-bar"><div class="progress-fill" style="width:${pct}%"></div></div>
        <div class="hint">${job.completed_urls} / ${job.total_urls} links processed</div>
        ${items}
      </div>`;
    })
    .join("");
}

async function loadJobs() {
  const jobs = await api("/api/jobs");
  renderJobs(jobs);
}

function downloadJob(jobId) {
  window.location.href = `${API}/api/jobs/${jobId}/download`;
}

loadJobs();
pollTimer = setInterval(loadJobs, 3000);
