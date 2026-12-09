for (const button of document.querySelectorAll("[data-open-panel]")) {
  const panel = document.getElementById(button.dataset.openPanel);
  button.addEventListener("click", () => panel.showModal());
}
