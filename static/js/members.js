(() => {
  "use strict";
  const input = document.getElementById("id_photo");
  const preview = document.getElementById("photo-preview");
  input?.addEventListener("change", () => {
    const file = input.files[0];
    if (!file) return;
    preview.src = URL.createObjectURL(file);
    preview.hidden = false;
  });
  const range = document.querySelector("[data-report-base]");
  document.querySelectorAll("[data-report]").forEach((button) => button.addEventListener("click", () => {
    const params = new URLSearchParams(new FormData(range));
    params.set("format", button.dataset.format);
    window.open(`${range.dataset.reportBase}${button.dataset.report}/?${params}`, "_blank");
  }));
})();
