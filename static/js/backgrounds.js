export async function setupBackgroundSettings(initialPreferences, requestPreferences) {
  const form = document.querySelector("#background-settings");
  const controls = document.querySelector("#background-controls");
  const save = document.querySelector("#save-background");
  const status = document.querySelector("#background-status");
  const errorMessage = document.querySelector("#background-error");
  const options = form.elements.namedItem("background");
  const media = document.querySelector("#background-media");
  let saved = document.body.dataset.theme;

  function showError(message = "") {
    errorMessage.textContent = message;
    errorMessage.hidden = !message;
  }

  function preview(identifier) {
    document.body.dataset.theme = identifier;
    const asset = document.getElementById(`background-${identifier}`);
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (asset && (!reduceMotion || asset.dataset.kind === "image")) {
      media.replaceChildren(asset.content.cloneNode(true));
    } else {
      media.replaceChildren();
    }
  }

  form.addEventListener("change", () => {
    preview(options.value);
    save.disabled = options.value === saved;
    status.textContent = save.disabled ? "" : "Previewing unsaved background.";
    showError();
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (controls.disabled || save.disabled) {
      return;
    }
    controls.disabled = true;
    status.textContent = "Saving background…";
    showError();
    try {
      const preferences = await requestPreferences({ background: options.value });
      saved = preferences.background;
      status.textContent = "Background saved.";
    } catch (error) {
      status.textContent = "";
      showError(`Could not save background. ${error.message}`);
    } finally {
      controls.disabled = false;
      save.disabled = options.value === saved;
    }
  });

  try {
    const preferences = await initialPreferences;
    saved = preferences.background;
    options.value = saved;
    preview(saved);
    controls.disabled = false;
    status.textContent = "";
  } catch (error) {
    status.textContent = "";
    showError(`Could not load the saved background. Refresh to retry. ${error.message}`);
  }
}
