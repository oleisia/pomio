(() => {
  const controls = document.querySelector("#task-controls");
  const form = document.querySelector("#task-form");
  const titleInput = document.querySelector("#task-title");
  const submitButton = document.querySelector("#task-submit");
  const cancelButton = document.querySelector("#task-cancel");
  const list = document.querySelector("#task-list");
  const emptyMessage = document.querySelector("#task-empty");
  const errorMessage = document.querySelector("#task-error");
  const activeTaskDisplay = document.querySelector("#active-task");
  const tasksUrl = controls.dataset.url;

  let tasks = [];
  let activeTaskId = null;
  let editingTaskId = null;

  async function requestTasks(method = "GET", id = null, data) {
    const url = id === null ? tasksUrl : `${tasksUrl}/${id}`;
    const options = { method, cache: "no-store" };
    if (data !== undefined) {
      options.headers = { "Content-Type": "application/json" };
      options.body = JSON.stringify(data);
    }
    const response = await fetch(url, options);
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.error || `Task request failed (${response.status}).`);
    }
    if (response.status !== 204) {
      return response.json();
    }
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
    submitButton.textContent = "Save task";
    cancelButton.hidden = false;
    titleInput.focus();
  }

  async function changeTasks(change) {
    controls.disabled = true;
    setTaskError();
    try {
      await change();
    } catch (error) {
      setTaskError(error.message);
    } finally {
      renderTasks();
      controls.disabled = false;
    }
  }

  function taskButton(text, action) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = text;
    button.addEventListener("click", action);
    return button;
  }

  function renderTasks() {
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
        renderTasks();
      });
      select.disabled = task.completed;
      const edit = taskButton("Edit", () => editTask(task));
      const remove = taskButton("Delete", () => changeTasks(async () => {
        await requestTasks("DELETE", task.id);
        tasks = tasks.filter((entry) => entry.id !== task.id);
        if (editingTaskId === task.id) {
          resetTaskForm();
        }
      }));
      item.append(label, " ", select, " ", edit, " ", remove);
      list.append(item);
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
    return changeTasks(async () => {
      if (editingTaskId === null) {
        const created = await requestTasks("POST", null, { title });
        tasks.push(created);
      } else {
        const updated = await requestTasks("PATCH", editingTaskId, { title });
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
  loadTasks();
})();
