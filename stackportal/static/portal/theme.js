(() => {
  let preference;
  try {
    preference = localStorage.getItem("stackportal-theme");
  } catch {
    // The browser can block local storage.
  }
  const dark = preference ? preference === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  document.documentElement.classList.toggle("dark", dark);
})();
