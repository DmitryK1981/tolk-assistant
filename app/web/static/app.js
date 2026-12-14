(() => {
  const capture = document.querySelector(".capture textarea");
  if (capture) {
    capture.addEventListener("keydown", (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
        event.preventDefault();
        capture.form.requestSubmit();
      }
    });
    capture.addEventListener("input", () => {
      capture.style.height = "auto";
      capture.style.height = Math.min(capture.scrollHeight, 340) + "px";
    });
  }

  document.querySelectorAll("[data-auto-submit] select").forEach((select) => {
    select.addEventListener("change", () => select.form.requestSubmit());
  });

  document.addEventListener("submit", (event) => {
    const form = event.target.closest("form[data-confirm]");
    if (form && !window.confirm(form.dataset.confirm)) {
      event.preventDefault();
    }
  });
})();
