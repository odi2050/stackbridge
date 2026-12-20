const job = document.querySelector("[data-job-status]");

if (job) {
  async function refresh() {
    try {
      const response = await fetch(job.dataset.jobStatus, {cache: "no-store"});
      if (!response.ok || response.redirected) {
        location.reload();
        return;
      }
      const data = await response.json();
      if (data.state === "done" || data.state === "failed") {
        location.reload();
        return;
      }
      const state = job.querySelector("[data-state]");
      state.textContent = data.label;
      state.className = "status " + data.state;
      job.querySelector("[data-phase]").textContent = data.phase;
    } catch (error) {
      job.querySelector("[data-phase]").textContent = "Reconnexion en cours…";
    }
    setTimeout(refresh, 2000);
  }
  setTimeout(refresh, 1000);
}
