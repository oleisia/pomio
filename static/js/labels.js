export function createLabelChip(label) {
  const chip = document.createElement("span");
  chip.className = "label-chip";
  const color = document.createElement("span");
  color.className = "label-chip-color";
  color.style.backgroundColor = label.color;
  color.setAttribute("aria-hidden", "true");
  chip.append(color, ` ${label.name}`);
  return chip;
}

export async function setupLabels(requestJson, onLabelsChanged, setTabsBusy) {
  const controls = document.querySelector("#label-controls");
  const form = document.querySelector("#label-form");
  const nameInput = document.querySelector("#label-name");
  const colorInput = document.querySelector("#label-color");
  const submitButton = document.querySelector("#label-submit");
  const cancelButton = document.querySelector("#label-cancel");
  const list = document.querySelector("#label-list");
  const count = document.querySelector("#label-count");
  const errorMessage = document.querySelector("#label-error");
  const url = controls.dataset.url;
  const limit = 10;
  let labels = [];
  let editingId = null;

  function setError(message = "") {
    errorMessage.textContent = message;
    errorMessage.hidden = !message;
  }

  function renderForm() {
    const editing = editingId !== null;
    submitButton.textContent = editing ? "Save label" : "Add label";
    submitButton.disabled = !editing && labels.length >= limit;
    cancelButton.hidden = !editing;
  }

  function resetForm() {
    editingId = null;
    form.reset();
    renderForm();
    setError();
  }

  async function changeLabels(change) {
    controls.disabled = true;
    setTabsBusy(true);
    setError();
    try {
      const deletedId = await change();
      renderLabels();
      onLabelsChanged(labels, deletedId);
    } catch (error) {
      setError(error.message);
    } finally {
      controls.disabled = false;
      setTabsBusy(false);
    }
  }

  function renderLabels() {
    const limitMessage = labels.length >= limit ? " Delete a label to add another." : "";
    count.textContent = `${labels.length} of ${limit} labels used.${limitMessage}`;
    renderForm();
    list.replaceChildren();

    for (const label of labels) {
      const item = document.createElement("li");
      const edit = document.createElement("button");
      edit.type = "button";
      edit.textContent = "Edit";
      edit.setAttribute("aria-label", `Edit label ${label.name}`);
      edit.addEventListener("click", () => {
        editingId = label.id;
        nameInput.value = label.name;
        colorInput.value = label.color;
        setError();
        renderForm();
        nameInput.focus();
      });

      const remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = "Delete";
      remove.setAttribute("aria-label", `Delete label ${label.name}`);
      remove.addEventListener("click", () => changeLabels(async () => {
        await requestJson(`${url}/${label.id}`, "DELETE");
        labels = labels.filter((entry) => entry.id !== label.id);
        if (editingId === label.id) {
          resetForm();
        }
        return label.id;
      }));
      item.append(createLabelChip(label), " ", edit, " ", remove);
      list.append(item);
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const name = nameInput.value.trim();
    if (!name) {
      setError("Enter a label name.");
      nameInput.focus();
      return;
    }
    const fields = { name, color: colorInput.value };
    changeLabels(async () => {
      if (editingId === null) {
        const created = await requestJson(url, "POST", fields);
        labels.push(created);
      } else {
        const updated = await requestJson(`${url}/${editingId}`, "PATCH", fields);
        labels = labels.map((entry) => entry.id === updated.id ? updated : entry);
      }
      resetForm();
    });
  });
  cancelButton.addEventListener("click", resetForm);

  try {
    labels = await requestJson(url);
    renderLabels();
    onLabelsChanged(labels);
    controls.disabled = false;
  } catch (error) {
    setError(`Could not load labels. Refresh to try again. ${error.message}`);
  }
}
