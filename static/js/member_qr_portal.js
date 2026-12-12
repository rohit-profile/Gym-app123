(() => {
  "use strict";
  document.querySelectorAll("[data-show]").forEach((button) => button.addEventListener("click", () => {
    const target = document.getElementById(button.dataset.show);
    target.hidden = !target.hidden;
    if (!target.hidden) target.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }));
  document.querySelector("[data-print-qr]")?.addEventListener("click", () => {
    document.body.classList.add("print-qr-only");
    window.print();
  });
  window.addEventListener("afterprint", () => document.body.classList.remove("print-qr-only"));
})();
