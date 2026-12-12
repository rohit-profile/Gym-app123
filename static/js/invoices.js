(() => {
  "use strict";
  document.getElementById("print")?.addEventListener("click", () => window.print());
  if (new URLSearchParams(location.search).has("autoprint")) window.addEventListener("load", () => window.print());

  document.querySelectorAll("[data-copy]").forEach((button) => button.addEventListener("click", async () => {
    const field = document.querySelector(button.dataset.copy);
    try { await navigator.clipboard.writeText(field.value); } catch { field.select(); document.execCommand("copy"); }
    button.textContent = "Copied";
  }));
  document.querySelectorAll("[data-share]").forEach((button) => button.addEventListener("click", async () => {
    if (navigator.share) {
      try { await navigator.share({ title: button.dataset.title, url: button.dataset.share }); } catch { /* cancelled */ }
    } else {
      document.querySelector("[data-copy]").click();
    }
  }));
  const frame = document.getElementById("preview");
  document.querySelectorAll("[data-template]").forEach((button) => button.addEventListener("click", () => {
    frame.src = `${frame.dataset.base}?template=${button.dataset.template}`;
    document.querySelectorAll("[data-template]").forEach((b) => b.classList.toggle("on", b === button));
  }));
})();
