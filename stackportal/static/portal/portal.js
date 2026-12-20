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
        if (data.result_url && new URL(document.referrer || location.href).pathname.startsWith("/apps/")) {
          location.assign(data.result_url);
          return;
        }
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

const theme = document.querySelector("[data-theme]");
if (theme) {
  const root = document.documentElement;
  theme.setAttribute("aria-pressed", String(root.classList.contains("dark")));
  theme.addEventListener("click", () => {
    const dark = root.classList.toggle("dark");
    theme.setAttribute("aria-pressed", String(dark));
    try {
      localStorage.setItem("stackportal-theme", dark ? "dark" : "light");
    } catch {
      // The preference still applies to this page.
    }
  });
}

const dropArea = document.querySelector("[data-drop-area]");
if (dropArea) {
  const fileInput = dropArea.querySelector("input[type=file]");
  dropArea.addEventListener("dragover", event => {
    event.preventDefault();
    dropArea.classList.add("drag-over");
  });
  dropArea.addEventListener("dragleave", () => dropArea.classList.remove("drag-over"));
  dropArea.addEventListener("drop", event => {
    event.preventDefault();
    dropArea.classList.remove("drag-over");
    if (event.dataTransfer.files.length) fileInput.files = event.dataTransfer.files;
  });
}
