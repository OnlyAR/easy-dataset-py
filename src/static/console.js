const state = {
  autoRefreshTimer: null,
  selectedFileIds: new Set(),
  selectedChunkIds: new Set(),
  expandedChunkId: null,
  selectedQuestionIds: new Set(),
  selectedEvalIds: new Set(),
  evalFilterType: "all",
  evalDatasets: [],
  datasets: [],
  configData: null,
};

function $(selector) {
  return document.querySelector(selector);
}

function eachNode(nodeList, callback) {
  var index;
  for (index = 0; index < nodeList.length; index += 1) {
    callback(nodeList[index], index);
  }
}

function escapeHtml(value) {
  return String(value == null ? "" : value)
    .replace(/\&/g, "&amp;")
    .replace(/\</g, "&lt;")
    .replace(/\>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showToast(message, isError = false) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.hidden = false;
  toast.style.background = isError ? "rgba(166, 55, 55, 0.92)" : "rgba(31, 27, 22, 0.88)";
  window.clearTimeout(showToast._timer);
  showToast._timer = window.setTimeout(() => {
    toast.hidden = true;
  }, 3200);
}

async function requestJson(url, options = {}) {
  const requestOptions = Object.assign({}, options);
  requestOptions.headers = Object.assign({}, options.headers || {});
  if (!(options.body instanceof FormData) && !requestOptions.headers["Content-Type"]) {
    requestOptions.headers["Content-Type"] = "application/json";
  }
  return window.EasyDatasetAuth.fetchJson(url, requestOptions);
}

function withProject(url) {
  var projectName = document.body.dataset.projectName;
  var separator = url.indexOf("?") !== -1 ? "&" : "?";
  return projectName ? url + separator + "project=" + encodeURIComponent(projectName) : url;
}

function renderProject(project) {
  var projectStatus = $("#project-status");
  var summary = $("#project-summary");
  if (!projectStatus || !summary) {
    return;
  }

  if (!project || project.status === "missing") {
    projectStatus.textContent = "未找到项目";
    projectStatus.className = "status-pill danger";
    summary.innerHTML = "";
    return;
  }

  projectStatus.textContent = "项目已加载";
  projectStatus.className = "status-pill success";
  summary.innerHTML = [
    { label: "导入文件", value: project.imported_files },
    { label: "文本分块", value: project.chunks },
    { label: "生成问题", value: project.questions },
    { label: "生成答案", value: project.datasets },
  ]
    .map(
      (item) => `
        <article class="metric-card">
          <strong>${escapeHtml(item.value)}</strong>
          <span>${escapeHtml(item.label)}</span>
        </article>
      `,
    )
    .join("");
}

function renderConfig(config) {
  var summary = $("#config-summary");
  var status = $("#config-status");
  var form = $("#config-form");
  var endpointInput = form ? form.querySelector('input[name="endpoint"]') : null;
  var modelInput = form ? form.querySelector('input[name="model_id"]') : null;
  var keyInput = form ? form.querySelector('input[name="api_key"]') : null;
  if (!summary) {
    return;
  }
  if (!config || !config.data) {
    state.configData = null;
    if (status) {
      status.textContent = "缺失";
      status.className = "status-pill danger";
    }
    summary.innerHTML = `
      <div class="config-row">
        <label>接口地址</label>
        <strong>未设置</strong>
      </div>
      <div class="config-row">
        <label>模型 ID</label>
        <strong>未设置</strong>
      </div>
      <div class="config-row">
        <label>API Key</label>
        <strong>******</strong>
      </div>
    `;
    return;
  }

  const data = config.data;
  state.configData = data;
  const hasEndpoint = Boolean(data.endpoint);
  const hasModel = Boolean(data.model_id);
  const hasApiKey = Boolean(data.api_key_set);
  if (status) {
    if (hasEndpoint && hasModel && hasApiKey) {
      status.textContent = "完整";
      status.className = "status-pill success";
    } else if (hasEndpoint && hasModel && !hasApiKey) {
      status.textContent = "缺失API-Key";
      status.className = "status-pill warning";
    } else {
      status.textContent = "缺失";
      status.className = "status-pill danger";
    }
  }
  if (endpointInput) {
    endpointInput.value = data.endpoint || "";
  }
  if (modelInput) {
    modelInput.value = data.model_id || "";
  }
  if (keyInput) {
    keyInput.value = "";
  }
  summary.innerHTML = `
    <div class="config-row">
      <label>接口地址：</label>
      <strong>${escapeHtml(data.endpoint || "未设置")}</strong>
    </div>
    <div class="config-row">
      <label>模型 ID：</label>
      <strong>${escapeHtml(data.model_id || "未设置")}</strong>
    </div>
    <div class="config-row">
      <label>API Key：</label>
      <strong>${data.api_key_set ? "******" : "未设置"}</strong>
    </div>
  `;
}

function statusClass(status) {
  if (status === "completed") return "success";
  if (status === "failed" || status === "cancelled") return "danger";
  if (status === "running") return "warning";
  return "neutral";
}

function statusLabel(status) {
  if (status === "completed") return "已完成";
  if (status === "failed") return "失败";
  if (status === "cancelled") return "已取消";
  if (status === "running") return "进行中";
  if (status === "pending") return "排队中";
  return status || "未知";
}

function splitStrategyLabel(strategy) {
  if (strategy === "recursive") return "递归切分";
  if (strategy === "text") return "按字数切分";
  return strategy || "未知";
}

function evalQuestionTypeLabel(questionType) {
  if (questionType === "single_choice") return "单选题";
  if (questionType === "multiple_choice") return "多选题";
  if (questionType === "true_false") return "判断题";
  if (questionType === "short_answer") return "简答题";
  if (questionType === "open_ended") return "开放题";
  return questionType || "未知";
}

function updateSelectionCount(nodeId, selectedCount, totalCount) {
  var counter = $("#" + nodeId);
  if (!counter) {
    return;
  }
  counter.textContent = "(" + selectedCount + "/" + totalCount + ")";
}

function getChunkPreview(content) {
  var text = String(content == null ? "" : content);
  if (text.length <= 100) {
    return {
      text: text,
      truncated: false,
    };
  }
  return {
    text: text.slice(0, 100) + "...",
    truncated: true,
  };
}

function renderTasks(tasks) {
  const container = $("#task-list");
  if (!container) {
    return;
  }
  if (!tasks.length) {
    container.className = "table-list empty-state";
    container.textContent = "暂无任务。";
    return;
  }

  container.className = "table-list";
  container.innerHTML = tasks
    .slice()
    .map(
      (task) => `
        <article class="table-row">
          <header>
            <div class="task-header-copy">
              <div class="task-title-line">
                <h3>任务 #${escapeHtml(task.id)} · ${escapeHtml(task.task_type)}</h3>
                <span class="status-pill ${statusClass(task.status)}">${escapeHtml(statusLabel(task.status))}</span>
                <span class="meta-chip">进度 ${escapeHtml(task.progress_current)}/${escapeHtml(task.progress_total)}</span>
              </div>
            </div>
            <div class="task-actions">
              ${
                task.status === "pending" || task.status === "running"
                  ? `<button class="task-cancel" data-task-id="${escapeHtml(task.id)}">取消任务</button>`
                  : ""
              }
            </div>
          </header>
          <div class="task-result"><code>${escapeHtml(task.result || task.error || task.payload || "无详细信息")}</code></div>
        </article>
      `,
    )
    .join("");

  eachNode(container.querySelectorAll("[data-task-id]"), function(button) {
    button.addEventListener("click", async () => {
      try {
        const taskId = button.getAttribute("data-task-id");
        await requestJson(withProject(`/api/tasks/${taskId}/cancel`), { method: "POST" });
        showToast(`任务 #${taskId} 已请求取消`);
        await loadCurrentSection();
      } catch (error) {
        showToast(error.message, true);
      }
    });
  });
}

function renderFiles(items) {
  const availableIds = new Set(items.map((item) => item.id));
  state.selectedFileIds = filterSelectedIds(state.selectedFileIds, availableIds);
  updateSelectionCount("file-list-count", state.selectedFileIds.size, items.length);

  renderSimpleRows(
    "#file-list",
    items,
    (item) => `
      <article class="table-row file-row">
        <div class="file-checkbox">
          <input
            type="checkbox"
            data-file-id="${escapeHtml(item.id)}"
            ${state.selectedFileIds.has(item.id) ? "checked" : ""}
          >
        </div>
        <div class="file-content">
          <header>
            <div class="task-title-line">
              <h3>${escapeHtml(item.original_name)}</h3>
              <div class="row-meta">
                <span class="meta-chip">格式 ${escapeHtml(item.format)}</span>
                <span class="meta-chip">文件 ID ${escapeHtml(item.id)}</span>
              </div>
            </div>
          </header>
          <p><strong>存储路径：</strong>${escapeHtml(item.stored_path)}</p>
          <p><strong>导入时间：</strong>${escapeHtml(item.imported_at || "无")}</p>
        </div>
      </article>
    `,
    "暂无文件。",
  );

  eachNode(document.querySelectorAll("[data-file-id]"), function(checkbox) {
    checkbox.addEventListener("change", () => {
      const fileId = Number(checkbox.getAttribute("data-file-id"));
      if (checkbox.checked) {
        state.selectedFileIds.add(fileId);
      } else {
        state.selectedFileIds.delete(fileId);
      }
      updateSelectionCount("file-list-count", state.selectedFileIds.size, items.length);
    });
  });
}

function renderSimpleRows(selector, items, renderItem, emptyText) {
  const container = $(selector);
  if (!container) {
    return;
  }
  if (!items.length) {
    container.className = "table-list empty-state";
    container.textContent = emptyText;
    return;
  }

  container.className = "table-list";
  container.innerHTML = items.map(renderItem).join("");
}

function renderChunks(items) {
  const availableIds = new Set(items.map((item) => item.id));
  state.selectedChunkIds = filterSelectedIds(state.selectedChunkIds, availableIds);
  if (state.expandedChunkId !== null && !availableIds.has(state.expandedChunkId)) {
    state.expandedChunkId = null;
  }
  updateSelectionCount("chunk-list-count", state.selectedChunkIds.size, items.length);

  renderSimpleRows(
    "#chunk-list",
    items,
    (item) => {
      const preview = getChunkPreview(item.content);
      const expanded = state.expandedChunkId === item.id;
      const displayText = expanded ? String(item.content == null ? "" : item.content) : preview.text;
      const showToggle = preview.truncated;
      return `
      <article class="table-row file-row">
        <div class="file-checkbox">
          <input
            type="checkbox"
            data-chunk-id="${escapeHtml(item.id)}"
            ${state.selectedChunkIds.has(item.id) ? "checked" : ""}
          >
        </div>
        <div class="file-content">
          <header>
            <div class="task-title-line">
              <h3>分块 #${escapeHtml(item.id)}</h3>
              <div class="row-meta">
                <span class="meta-chip">文件 ${escapeHtml(item.file_id)}</span>
                <span class="meta-chip">序号 ${escapeHtml(item.chunk_index)}</span>
                <span class="meta-chip">策略 ${escapeHtml(splitStrategyLabel(item.strategy))}</span>
              </div>
            </div>
          </header>
          <div class="chunk-content-block">
            <p>${escapeHtml(displayText)}</p>
            ${
              showToggle
                ? `<button type="button" class="secondary-link chunk-toggle" data-chunk-toggle-id="${escapeHtml(item.id)}">${expanded ? "收起详情" : "展开详情"}</button>`
                : ""
            }
          </div>
        </div>
      </article>
    `;
    },
    "暂无分块。",
  );

  eachNode(document.querySelectorAll("[data-chunk-id]"), function(checkbox) {
    checkbox.addEventListener("change", () => {
      const chunkId = Number(checkbox.getAttribute("data-chunk-id"));
      if (checkbox.checked) {
        state.selectedChunkIds.add(chunkId);
      } else {
        state.selectedChunkIds.delete(chunkId);
      }
      updateSelectionCount("chunk-list-count", state.selectedChunkIds.size, items.length);
    });
  });

  eachNode(document.querySelectorAll("[data-chunk-toggle-id]"), function(button) {
    button.addEventListener("click", function() {
      var chunkId = Number(button.getAttribute("data-chunk-toggle-id"));
      if (state.expandedChunkId === chunkId) {
        state.expandedChunkId = null;
      } else {
        state.expandedChunkId = chunkId;
      }
      renderChunks(items);
    });
  });
}

function renderQa(questions, datasets) {
  state.datasets = datasets;
  const datasetMap = new Map(datasets.map((item) => [item.question_id, item]));
  const availableIds = new Set(questions.map((item) => item.id));
  state.selectedQuestionIds = filterSelectedIds(state.selectedQuestionIds, availableIds);
  updateSelectionCount("qa-list-count", state.selectedQuestionIds.size, questions.length);
  renderSimpleRows(
    "#qa-list",
    questions,
    (item) => {
      const dataset = datasetMap.get(item.id);
      return `
      <article class="table-row file-row">
        <div class="file-checkbox">
          <input
            type="checkbox"
            data-question-id="${escapeHtml(item.id)}"
            ${state.selectedQuestionIds.has(item.id) ? "checked" : ""}
          >
        </div>
        <div class="file-content">
          <header>
            <div class="task-title-line">
              <h3>${dataset ? "问答" : "问题"} #${escapeHtml(item.id)}</h3>
              <div class="row-meta">
                <span class="meta-chip">分块 ${escapeHtml(item.chunk_id)}</span>
                <span class="meta-chip">序号 ${escapeHtml(item.question_index)}</span>
                <span class="meta-chip ${dataset ? "meta-chip-success" : "meta-chip-warning"}">${dataset ? "已生成答案" : "待生成答案"}</span>
              </div>
            </div>
          </header>
          <p><strong>问题：</strong>${escapeHtml(item.content)}</p>
          ${
            dataset
              ? `<p><strong>答案：</strong>${escapeHtml(dataset.answer)}</p>`
              : `<p class="muted-copy">当前问题尚未生成答案。</p>`
          }
        </div>
      </article>
      `;
    },
    "暂无问答。",
  );

  eachNode(document.querySelectorAll("[data-question-id]"), function(checkbox) {
    checkbox.addEventListener("change", () => {
      const questionId = Number(checkbox.getAttribute("data-question-id"));
      if (checkbox.checked) {
        state.selectedQuestionIds.add(questionId);
      } else {
        state.selectedQuestionIds.delete(questionId);
      }
      updateSelectionCount("qa-list-count", state.selectedQuestionIds.size, questions.length);
    });
  });
}

function renderEvalDatasets(items) {
  state.evalDatasets = items;
  const filteredItems = state.evalFilterType === "all"
    ? items
    : items.filter((item) => item.question_type === state.evalFilterType);
  const availableIds = new Set(filteredItems.map((item) => item.id));
  state.selectedEvalIds = filterSelectedIds(state.selectedEvalIds, availableIds);
  updateSelectionCount("eval-list-count", state.selectedEvalIds.size, filteredItems.length);
  renderSimpleRows(
    "#eval-list",
    filteredItems,
    (item) => {
      const options = Array.isArray(item.options) ? item.options : [];
      const correctAnswer = Array.isArray(item.correct_answer)
        ? item.correct_answer.join(", ")
        : item.correct_answer;
      return `
      <article class="table-row file-row">
        <div class="file-checkbox">
          <input
            type="checkbox"
            data-eval-id="${escapeHtml(item.id)}"
            ${state.selectedEvalIds.has(item.id) ? "checked" : ""}
          >
        </div>
        <div class="file-content">
          <header>
            <div class="task-title-line">
              <h3>测试题 #${escapeHtml(item.id)}</h3>
              <div class="row-meta">
                <span class="meta-chip">分块 ${escapeHtml(item.chunk_id)}</span>
                <span class="meta-chip">序号 ${escapeHtml(item.question_index)}</span>
                <span class="meta-chip">${escapeHtml(evalQuestionTypeLabel(item.question_type))}</span>
              </div>
            </div>
          </header>
          <p><strong>题目：</strong>${escapeHtml(item.question)}</p>
          ${
            options.length
              ? `<p><strong>选项：</strong>${options.map((option, index) => `${String.fromCharCode(65 + index)}. ${escapeHtml(option)}`).join(" / ")}</p>`
              : ""
          }
          <p><strong>标准答案：</strong>${escapeHtml(correctAnswer)}</p>
          ${item.note ? `<p><strong>备注：</strong>${escapeHtml(item.note)}</p>` : ""}
        </div>
      </article>
      `;
    },
    "暂无测试集。",
  );

  eachNode(document.querySelectorAll("[data-eval-id]"), function(checkbox) {
    checkbox.addEventListener("change", () => {
      const evalId = Number(checkbox.getAttribute("data-eval-id"));
      if (checkbox.checked) {
        state.selectedEvalIds.add(evalId);
      } else {
        state.selectedEvalIds.delete(evalId);
      }
      updateSelectionCount("eval-list-count", state.selectedEvalIds.size, filteredItems.length);
    });
  });
}

function getFilteredEvalDatasets() {
  if (state.evalFilterType === "all") {
    return state.evalDatasets;
  }
  return state.evalDatasets.filter(function(item) {
    return item.question_type === state.evalFilterType;
  });
}

async function loadProject() {
  const payload = await requestJson(withProject("/api/project"));
  renderProject(payload);
}

async function loadFiles() {
  const payload = await requestJson(withProject("/api/files"));
  renderFiles(payload.data || []);
}

async function loadConfig() {
  const payload = await requestJson(withProject("/api/config"));
  renderConfig(payload);
}

async function loadTasks() {
  const payload = await requestJson(withProject("/api/tasks"));
  renderTasks(payload.data || []);
}

async function loadChunks() {
  const payload = await requestJson(withProject("/api/chunks"));
  renderChunks(payload.data || []);
}

async function loadQuestions() {
  const [questionsPayload, datasetsPayload] = await Promise.all([
    requestJson(withProject("/api/questions")),
    requestJson(withProject("/api/datasets")),
  ]);
  renderQa(questionsPayload.data || [], datasetsPayload.data || []);
}

async function loadEvalDatasets() {
  const payload = await requestJson(withProject("/api/eval-datasets"));
  renderEvalDatasets(payload.data || []);
}

async function loadCurrentSection() {
  const section = document.body.dataset.consoleSection;
  const loaders = {
    overview: () => Promise.all([loadProject(), loadConfig()]),
    files: () => Promise.all([loadFiles()]),
    tasks: () => Promise.all([loadTasks()]),
    chunks: () => Promise.all([loadChunks()]),
    qa: () => Promise.all([loadQuestions()]),
    evals: () => Promise.all([loadEvalDatasets()]),
  };

  const loader = loaders[section];
  if (!loader) {
    return;
  }
  await loader();
}

function bindForm(selector, handler) {
  var form = $(selector);
  if (!form) {
    return;
  }
  form.addEventListener("submit", function(event) {
    event.preventDefault();
    var formData = new FormData(event.currentTarget);
    handler(formData).then(function() {
      return loadCurrentSection();
    }).then(function() {
      if (document.body.dataset.consoleSection !== "tasks") {
        return loadTasks().catch(function() {});
      }
    }).catch(function(error) {
      showToast(error.message, true);
    });
  });
}

function clearSelections(selector, selectedIds, attributeName) {
  eachNode(document.querySelectorAll(selector), function(checkbox) {
    checkbox.checked = false;
    selectedIds.delete(Number(checkbox.getAttribute(attributeName)));
  });
}

function setToArray(idSet) {
  var values = [];
  idSet.forEach(function(value) {
    values.push(value);
  });
  return values;
}

function filterSelectedIds(selectedSet, availableIds) {
  var nextSet = new Set();
  selectedSet.forEach(function(value) {
    if (availableIds.has(value)) {
      nextSet.add(value);
    }
  });
  return nextSet;
}

function initialize() {
  var el;

  el = $("#page-refresh");
  if (el) { el.addEventListener("click", function() {
    loadCurrentSection().catch(function(error) { showToast(error.message, true); });
  }); }

  el = $("#reload-config");
  if (el) { el.addEventListener("click", function() {
    loadConfig().catch(function(error) { showToast(error.message, true); });
  }); }

  el = $("#edit-config");
  if (el) { el.addEventListener("click", function() {
    var summary = $("#config-summary");
    var configForm = $("#config-form");
    if (summary) { summary.style.display = "none"; }
    if (configForm) { configForm.classList.remove("hidden-form"); }
  }); }

  el = $("#cancel-config-edit");
  if (el) { el.addEventListener("click", function() {
    var summary = $("#config-summary");
    var configForm = $("#config-form");
    if (summary) { summary.style.display = ""; }
    if (configForm) { configForm.classList.add("hidden-form"); }
    loadConfig().catch(function(error) { showToast(error.message, true); });
  }); }

  el = $("#select-all-files");
  if (el) { el.addEventListener("click", function() {
    eachNode(document.querySelectorAll("[data-file-id]"), function(checkbox) {
      checkbox.checked = true;
      state.selectedFileIds.add(Number(checkbox.getAttribute("data-file-id")));
    });
  }); }

  el = $("#clear-all-files");
  if (el) { el.addEventListener("click", function() {
    clearSelections("[data-file-id]", state.selectedFileIds, "data-file-id");
  }); }

  el = $("#select-all-chunks");
  if (el) { el.addEventListener("click", function() {
    eachNode(document.querySelectorAll("[data-chunk-id]"), function(checkbox) {
      checkbox.checked = true;
      state.selectedChunkIds.add(Number(checkbox.getAttribute("data-chunk-id")));
    });
  }); }

  el = $("#clear-all-chunks");
  if (el) { el.addEventListener("click", function() {
    clearSelections("[data-chunk-id]", state.selectedChunkIds, "data-chunk-id");
  }); }

  el = $("#delete-selected-files");
  if (el) { el.addEventListener("click", function() {
    if (!state.selectedFileIds.size) {
      showToast("请先选择要删除的文件。", true);
      return;
    }

    var checkedCheckboxes = document.querySelectorAll("[data-file-id]:checked");
    var names = [];
    for (var i = 0; i < checkedCheckboxes.length; i++) {
      var row = checkedCheckboxes[i].closest(".file-row");
      var h3 = row ? row.querySelector("h3") : null;
      var text = h3 ? h3.textContent : null;
      if (text) { names.push(text.trim()); }
    }
    var label = names.length === 1 ? names[0] : names.length + " 个文件";
    if (!window.confirm("是否删除 " + label + "？")) {
      return;
    }

    requestJson(withProject("/api/files/delete"), {
      method: "POST",
      body: JSON.stringify({ file_ids: setToArray(state.selectedFileIds) }),
    }).then(function() {
      state.selectedFileIds.clear();
      showToast("文件已删除");
      loadFiles();
      loadTasks().catch(function() {});
    }).catch(function(error) {
      showToast(error.message, true);
    });
  }); }

  el = $("#delete-selected-chunks");
  if (el) { el.addEventListener("click", function() {
    if (!state.selectedChunkIds.size) {
      showToast("请先选择要删除的分块。", true);
      return;
    }

    var count = state.selectedChunkIds.size;
    if (!window.confirm("是否删除 " + count + " 个分块？")) {
      return;
    }

    requestJson(withProject("/api/chunks/delete"), {
      method: "POST",
      body: JSON.stringify({ chunk_ids: setToArray(state.selectedChunkIds) }),
    }).then(function() {
      state.selectedChunkIds.clear();
      showToast("分块已删除");
      loadChunks();
      loadTasks().catch(function() {});
    }).catch(function(error) {
      showToast(error.message, true);
    });
  }); }

  el = $("#select-all-qa");
  if (el) { el.addEventListener("click", function() {
    eachNode(document.querySelectorAll("[data-question-id]"), function(checkbox) {
      checkbox.checked = true;
      state.selectedQuestionIds.add(Number(checkbox.getAttribute("data-question-id")));
    });
  }); }

  el = $("#clear-all-qa");
  if (el) { el.addEventListener("click", function() {
    clearSelections("[data-question-id]", state.selectedQuestionIds, "data-question-id");
  }); }

  el = $("#delete-selected-qa");
  if (el) { el.addEventListener("click", function() {
    if (!state.selectedQuestionIds.size) {
      showToast("请先选择要删除的问题。", true);
      return;
    }

    var count = state.selectedQuestionIds.size;
    if (!window.confirm("是否删除 " + count + " 个问题/问答？")) {
      return;
    }

    requestJson(withProject("/api/questions/delete"), {
      method: "POST",
      body: JSON.stringify({ question_ids: setToArray(state.selectedQuestionIds) }),
    }).then(function() {
      state.selectedQuestionIds.clear();
      showToast("问答已删除");
      loadQuestions();
      loadTasks().catch(function() {});
    }).catch(function(error) {
      showToast(error.message, true);
    });
  }); }

  el = $("#select-all-evals");
  if (el) { el.addEventListener("click", function() {
    eachNode(document.querySelectorAll("[data-eval-id]"), function(checkbox) {
      checkbox.checked = true;
      state.selectedEvalIds.add(Number(checkbox.getAttribute("data-eval-id")));
    });
  }); }

  el = $("#clear-all-evals");
  if (el) { el.addEventListener("click", function() {
    clearSelections("[data-eval-id]", state.selectedEvalIds, "data-eval-id");
  }); }

  el = $("#delete-selected-evals");
  if (el) { el.addEventListener("click", function() {
    if (!state.selectedEvalIds.size) {
      showToast("请先选择要删除的测试题。", true);
      return;
    }
    var count = state.selectedEvalIds.size;
    if (!window.confirm("是否删除 " + count + " 个测试题？")) {
      return;
    }

    requestJson(withProject("/api/eval-datasets/delete"), {
      method: "POST",
      body: JSON.stringify({ eval_dataset_ids: setToArray(state.selectedEvalIds) }),
    }).then(function() {
      state.selectedEvalIds.clear();
      showToast("测试题已删除");
      loadEvalDatasets();
      loadTasks().catch(function() {});
    }).catch(function(error) {
      showToast(error.message, true);
    });
  }); }

  eachNode(document.querySelectorAll('input[name="eval_filter_type"]'), function(radio) {
    radio.addEventListener("change", function() {
      if (radio.checked) {
        state.evalFilterType = radio.value;
        renderEvalDatasets(state.evalDatasets);
      }
    });
  });

  el = $("#export-selected-eval-type");
  if (el) { el.addEventListener("click", function() {
    var filteredItems = getFilteredEvalDatasets();
    if (!filteredItems.length) {
      showToast("当前没有可导出的测试集。", true);
      return;
    }
    var currentType = state.evalFilterType;
    var query = "format=json";
    if (currentType !== "all") {
      query += "&question_type=" + encodeURIComponent(currentType);
    }
    window.EasyDatasetAuth.download(withProject("/api/eval-datasets/export?" + query)).then(function() {
      showToast("已开始下载测试集");
    }).catch(function(error) {
      showToast(error.message, true);
    });
  }); }

  bindForm("#config-form", function(formData) {
    var payload = {
      endpoint: String(formData.get("endpoint") || ""),
      model_id: String(formData.get("model_id") || ""),
      api_key: String(formData.get("api_key") || ""),
    };
    return requestJson(withProject("/api/config"), { method: "POST", body: JSON.stringify(payload) }).then(function() {
      var summary = $("#config-summary");
      var configForm = $("#config-form");
      if (summary) { summary.style.display = ""; }
      if (configForm) { configForm.classList.add("hidden-form"); }
      showToast("模型配置已保存");
    });
  });

  bindForm("#import-form", function(formData) {
    return requestJson(withProject("/api/upload"), {
      method: "POST",
      body: formData,
    }).then(function() {
      showToast("文件上传完成");
    });
  });

  bindForm("#split-form", function(formData) {
    if (!state.selectedFileIds.size) {
      return Promise.reject(new Error("请先在文件列表中选择至少一个文档。"));
    }
    return requestJson(withProject("/api/tasks/split"), {
      method: "POST",
      body: JSON.stringify({
        strategy: formData.get("strategy"),
        chunk_size: Number(formData.get("chunk_size") || 1500),
        chunk_overlap: Number(formData.get("chunk_overlap") || 200),
        file_ids: setToArray(state.selectedFileIds),
      }),
    }).then(function() {
      showToast("已创建分块任务");
    });
  });

  bindForm("#questions-form", function(formData) {
    if (!state.selectedChunkIds.size) {
      return Promise.reject(new Error("请先在分块列表中选择至少一个分块。"));
    }
    return requestJson(withProject("/api/tasks/generate-questions"), {
      method: "POST",
      body: JSON.stringify({
        count: Number(formData.get("count") || 3),
        chunk_ids: setToArray(state.selectedChunkIds),
        language: "zh",
      }),
    }).then(function() {
      showToast("已创建问题生成任务");
    });
  });

  bindForm("#eval-form", function(formData) {
    if (!state.selectedChunkIds.size) {
      return Promise.reject(new Error("请先在分块列表中选择至少一个分块。"));
    }
    return requestJson(withProject("/api/tasks/generate-eval-datasets"), {
      method: "POST",
      body: JSON.stringify({
        chunk_ids: setToArray(state.selectedChunkIds),
        language: "zh",
        question_type: String(formData.get("question_type") || "single_choice"),
        count: Number(formData.get("count") || 3),
      }),
    }).then(function() {
      showToast("已创建测试集生成任务");
    });
  });

  bindForm("#answers-form", function() {
    if (!state.selectedQuestionIds.size) {
      return Promise.reject(new Error("请先在问答列表中选择至少一个问题。"));
    }
    return requestJson(withProject("/api/tasks/generate-answers"), {
      method: "POST",
      body: JSON.stringify({ question_ids: setToArray(state.selectedQuestionIds), language: "zh" }),
    }).then(function() {
      showToast("已创建答案生成任务");
    });
  });

  bindForm("#export-form", function() {
    if (!state.datasets.length) {
      return Promise.reject(new Error("当前没有可导出的训练集。"));
    }
    var format = "json";
    var downloadUrl = withProject("/api/export/download?format=" + encodeURIComponent(format));
    return window.EasyDatasetAuth.download(downloadUrl).then(function() {
      showToast("已开始下载导出文件");
    });
  });

  loadCurrentSection().catch(function(error) { showToast(error.message, true); });
  state.autoRefreshTimer = window.setInterval(function() {
    if (document.body.dataset.consoleSection === "evals") {
      loadEvalDatasets().catch(function() {});
      return;
    }
    if (document.body.dataset.consoleSection === "tasks" || document.body.dataset.consoleSection === "overview") {
      loadTasks().catch(function() {});
    }
  }, 3000);
}

window.addEventListener("DOMContentLoaded", async function() {
  await window.EasyDatasetAuth.ensureUnlocked();
  initialize();
});
