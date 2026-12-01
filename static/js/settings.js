import { applyTimerPreferences } from "./timer.js";
import { setupBackgroundSettings } from "./backgrounds.js";

const form = document.querySelector("#timer-settings");
const controls = document.querySelector("#settings-controls");
const restoreButton = document.querySelector("#restore-timer-defaults");
const status = document.querySelector("#settings-status");
const errorMessage = document.querySelector("#settings-error");
const defaults = JSON.parse(form.dataset.defaults);
const names = Object.keys(defaults);

function showError(message = "") {
  errorMessage.textContent = message;
  errorMessage.hidden = !message;
}

function showPreferences(preferences) {
  for (const name of names) {
    form.elements.namedItem(name).value = preferences[name];
  }
  applyTimerPreferences(preferences);
}

async function requestPreferences(preferences) {
  const options = { cache: "no-store" };
  if (preferences !== undefined) {
    options.method = "PATCH";
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(preferences);
  }
  const response = await fetch(form.dataset.url, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error || `Request failed (${response.status}).`);
  }
  return response.json();
}

async function loadPreferences(initialPreferences) {
  try {
    showPreferences(await initialPreferences);
    controls.disabled = false;
    status.textContent = "";
  } catch (error) {
    showPreferences(defaults);
    status.textContent = "";
    showError(`Could not load preferences. The timer is using defaults. Refresh to retry. ${error.message}`);
  }
}

async function savePreferences(preferences, confirmation) {
  controls.disabled = true;
  showError();
  status.textContent = "Saving timer preferences…";
  try {
    showPreferences(await requestPreferences(preferences));
    status.textContent = confirmation;
  } catch (error) {
    status.textContent = "";
    showError(`Could not save preferences. ${error.message}`);
  } finally {
    controls.disabled = false;
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const fields = Object.fromEntries(names.map((name) => [name, form.elements.namedItem(name).valueAsNumber]));
  savePreferences(fields, "Timer preferences saved.");
});

restoreButton.addEventListener("click", () => savePreferences(defaults, "Default durations restored."));

const initialPreferences = requestPreferences();
loadPreferences(initialPreferences);
setupBackgroundSettings(initialPreferences, requestPreferences);
