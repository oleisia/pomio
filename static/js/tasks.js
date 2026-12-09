import { createLabelChip, setupLabels } from "./labels.js";

(() => {
  const controls = document.querySelector("#task-controls");
  const form = document.querySelector("#task-form");
  const titleInput = document.querySelector("#task-title");
  const labelInput = document.querySelector("#task-label");
  const submitButton = document.querySelector("#task-submit");
  const cancelButton = document.querySelector("#task-cancel");
  const list = document.querySelector("#task-list");
  const emptyMessage = document.querySelector("#task-empty");
  const errorMessage = document.querySelector("#task-error");
  const activeTaskDisplay = document.querySelector("#active-task");
  const tasksUrl = controls.dataset.url;
  const tabs = [...document.querySelectorAll(".task-tabs [role=tab]")];

  let tasks = [];
  let activeTaskId = null;
  let editingTaskId = null;
  let labels = [];

  async function requestJson(url, method = "GET", data) {
    const options = { method, cache: "no-store" };
    if (data !== undefined) {
      options.headers = { "Content-Type": "application/json" };
      options.body = JSON.stringify(data);
    }
    const response = await fetch(url, options);
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.error || `Request failed (${response.status}).`);
    }
    if (response.status !== 204) {
      return response.json();
    }
  }

  function requestTasks(method = "GET", id = null, data) {
    return requestJson(id === null ? tasksUrl : `${tasksUrl}/${id}`, method, data);
  }

  function setTabsBusy(busy) {
    for (const tab of tabs) {
      tab.disabled = busy;
    }
  }

  function openTab(index) {
    for (const [position, tab] of tabs.entries()) {
      const selected = position === index;
      tab.setAttribute("aria-selected", String(selected));
      tab.tabIndex = selected ? 0 : -1;
      document.getElementById(tab.getAttribute("aria-controls")).hidden = !selected;
    }
    tabs[index].focus();
  }

  function updateTaskLabels(savedLabels, deletedId) {
    const editingTask = tasks.find((task) => task.id === editingTaskId);
    const selected = labelInput.disabled ? String(editingTask?.label_id ?? "") : labelInput.value;
    labels = savedLabels;
    if (deletedId !== undefined) {
      tasks = tasks.map((task) => task.label_id === deletedId ? { ...task, label_id: null } : task);
    }
    labelInput.replaceChildren(new Option("No label", ""));
    for (const label of labels) {
      labelInput.add(new Option(label.name, String(label.id)));
    }
    labelInput.value = labels.some((label) => String(label.id) === selected) ? selected : "";
    labelInput.disabled = false;
    renderTasks();
  }

  function setTaskError(message = "") {
    errorMessage.textContent = message;
    errorMessage.hidden = !message;
  }

  function resetTaskForm() {
    editingTaskId = null;
    form.reset();
    submitButton.textContent = "Add task";
    cancelButton.hidden = true;
  }

  function editTask(task) {
    editingTaskId = task.id;
    titleInput.value = task.title;
    labelInput.value = labels.some((label) => label.id === task.label_id) ? String(task.label_id) : "";
    submitButton.textContent = "Save task";
    cancelButton.hidden = false;
    titleInput.focus();
  }

  async function changeTasks(change) {
    controls.disabled = true;
    setTabsBusy(true);
    setTaskError();
    try {
      await change();
    } catch (error) {
      setTaskError(error.message);
    } finally {
      renderTasks();
      controls.disabled = false;
      setTabsBusy(false);
    }
  }

  function taskButton(text, action) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = text;
    button.addEventListener("click", action);
    return button;
  }

  function renderTasks(focusTaskId = null) {
    const activeTask = tasks.find((task) => task.id === activeTaskId && !task.completed);
    activeTaskId = activeTask?.id ?? null;
    activeTaskDisplay.textContent = activeTask?.title ?? "None selected";
    emptyMessage.hidden = tasks.length > 0;
    list.replaceChildren();

    for (const task of tasks) {
      const item = document.createElement("li");
      const label = document.createElement("label");
      const completed = document.createElement("input");
      completed.type = "checkbox";
      completed.checked = task.completed;
      completed.setAttribute("aria-label", `Completed: ${task.title}`);
      completed.addEventListener("change", () => changeTasks(async () => {
        const updated = await requestTasks("PATCH", task.id, { completed: completed.checked });
        tasks = tasks.map((entry) => entry.id === updated.id ? updated : entry);
      }));
      label.append(completed, ` ${task.title}`);

      const select = taskButton(task.id === activeTaskId ? "Clear active" : "Set active", () => {
        activeTaskId = task.id === activeTaskId ? null : task.id;
        renderTasks(task.id);
      });
      select.disabled = task.completed;
      select.setAttribute("aria-pressed", String(task.id === activeTaskId));
      const edit = taskButton("Edit", () => editTask(task));
      const remove = taskButton("Delete", () => changeTasks(async () => {
        await requestTasks("DELETE", task.id);
        tasks = tasks.filter((entry) => entry.id !== task.id);
        if (editingTaskId === task.id) {
          resetTaskForm();
        }
      }));
      item.append(label, " ");
      const assignedLabel = labels.find((entry) => entry.id === task.label_id);
      if (assignedLabel) {
        item.append(createLabelChip(assignedLabel), " ");
      }
      item.append(select, " ", edit, " ", remove);
      list.append(item);
      if (task.id === focusTaskId) {
        select.focus();
      }
    }
  }

  function saveTask(event) {
    event.preventDefault();
    const title = titleInput.value.trim();
    if (!title) {
      setTaskError("Enter a task title.");
      titleInput.focus();
      return;
    }
    const fields = { title };
    if (!labelInput.disabled) {
      fields.label_id = labelInput.value ? Number(labelInput.value) : null;
    }
    return changeTasks(async () => {
      if (editingTaskId === null) {
        const created = await requestTasks("POST", null, fields);
        tasks.push(created);
      } else {
        const updated = await requestTasks("PATCH", editingTaskId, fields);
        tasks = tasks.map((task) => task.id === updated.id ? updated : task);
      }
      resetTaskForm();
    });
  }

  async function loadTasks() {
    try {
      tasks = await requestTasks();
      renderTasks();
      controls.disabled = false;
    } catch (error) {
      setTaskError(`Could not load tasks. Refresh to try again. ${error.message}`);
    }
  }

  form.addEventListener("submit", saveTask);
  cancelButton.addEventListener("click", resetTaskForm);
  for (const [index, tab] of tabs.entries()) {
    tab.addEventListener("click", () => openTab(index));
    tab.addEventListener("keydown", (event) => {
      const target = { ArrowLeft: 1 - index, ArrowRight: 1 - index, Home: 0, End: 1 }[event.key];
      if (target !== undefined) {
        event.preventDefault();
        openTab(target);
      }
    });
  }
  // Load tasks first so the first API call can establish a session if needed.
  loadTasks().then(() => setupLabels(requestJson, updateTaskLabels, setTabsBusy));
})();
