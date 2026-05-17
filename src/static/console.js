const state = {
  autoRefreshTimer: null,
  selectedFileIds: new Set(),
  fileTotal: 0,
  filePage: 1,
  taskPage: 1,
  chunks: [],
  selectedChunkIds: new Set(),
  chunkTotal: 0,
  chunkPage: 1,
  expandedChunkId: null,
  selectedQuestionIds: new Set(),
  questionTotal: 0,
  qaPage: 1,
  selectedEvalIds: new Set(),
  evalTotal: 0,
  evalPage: 1,
  evalFilterType: "all",
  evalDatasets: [],
  evalModels: [],
  evalModelPage: 1,
  questionBanks: [],
  questionBankListPage: 1,
  activeQuestionBankId: null,
  questionBankDetail: null,
  questionBankDetailFilterType: "all",
  questionBankDetailPage: 1,
  modelEvalTasks: [],
  modelEvalTaskPage: 1,
  questionBankSelectedEvalIds: new Set(),
  questionBankCurrentPageEvalIds: [],
  questionBankFilterType: "all",
  questionBankPage: 1,
  activeModelEvalTab: "models",
  activeModelEvalTaskId: null,
  datasets: [],
  configData: null,
  evalImportHelpMarkdown: "",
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

function renderInlineMarkdown(value) {
  return escapeHtml(value)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/__([^_]+)__/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>")
    .replace(/_([^_]+)_/g, "<em>$1</em>");
}

function renderMarkdown(value) {
  const lines = String(value == null ? "" : value).replace(/\r\n/g, "\n").split("\n");
  const html = [];
  let paragraph = [];
  let listItems = [];
  let tableRows = [];
  let inCodeBlock = false;
  let codeLanguage = "";
  let codeLines = [];

  function flushParagraph() {
    if (!paragraph.length) {
      return;
    }
    html.push("<p>" + renderInlineMarkdown(paragraph.join(" ")) + "</p>");
    paragraph = [];
  }

  function flushList() {
    if (!listItems.length) {
      return;
    }
    html.push("<ul>" + listItems.map(function(item) {
      return "<li>" + renderInlineMarkdown(item) + "</li>";
    }).join("") + "</ul>");
    listItems = [];
  }

  function flushTable() {
    if (!tableRows.length) {
      return;
    }
    const rows = tableRows.slice();
    tableRows = [];
    if (rows.length >= 2 && rows[1].every(function(cell) { return /^:?-{3,}:?$/.test(cell.trim()); })) {
      const headCells = rows[0].map(function(cell) {
        return "<th>" + renderInlineMarkdown(cell.trim()) + "</th>";
      }).join("");
      const bodyRows = rows.slice(2).map(function(row) {
        return "<tr>" + row.map(function(cell) {
          return "<td>" + renderInlineMarkdown(cell.trim()) + "</td>";
        }).join("") + "</tr>";
      }).join("");
      html.push("<table><thead><tr>" + headCells + "</tr></thead><tbody>" + bodyRows + "</tbody></table>");
      return;
    }
    rows.forEach(function(row) {
      paragraph.push(row.join(" | "));
    });
  }

  function flushCodeBlock() {
    const languageClass = codeLanguage ? " language-" + escapeHtml(codeLanguage) : "";
    html.push("<pre><code class=\"" + languageClass.trim() + "\">" + escapeHtml(codeLines.join("\n")) + "</code></pre>");
    inCodeBlock = false;
    codeLanguage = "";
    codeLines = [];
  }

  function parseTableRow(line) {
    if (line.indexOf("|") === -1) {
      return null;
    }
    const trimmed = line.trim();
    const content = trimmed.replace(/^\|/, "").replace(/\|$/, "");
    const cells = content.split("|").map(function(cell) { return cell.trim(); });
    return cells.length > 1 ? cells : null;
  }

  lines.forEach(function(line) {
    const trimmed = line.trim();
    let match;
    if (inCodeBlock) {
      if (trimmed.indexOf("```") === 0) {
        flushCodeBlock();
        return;
      }
      codeLines.push(line);
      return;
    }
    match = trimmed.match(/^```([A-Za-z0-9_-]*)\s*$/);
    if (match) {
      flushParagraph();
      flushList();
      flushTable();
      inCodeBlock = true;
      codeLanguage = match[1] || "";
      codeLines = [];
      return;
    }
    if (!trimmed) {
      flushParagraph();
      flushList();
      flushTable();
      return;
    }
    match = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (match) {
      flushParagraph();
      flushList();
      flushTable();
      html.push("<h" + match[1].length + ">" + renderInlineMarkdown(match[2]) + "</h" + match[1].length + ">");
      return;
    }
    match = trimmed.match(/^[-*+]\s+(.+)$/);
    if (match) {
      flushParagraph();
      flushTable();
      listItems.push(match[1]);
      return;
    }
    match = trimmed.match(/^\d+[.)]\s+(.+)$/);
    if (match) {
      flushParagraph();
      flushTable();
      listItems.push(match[1]);
      return;
    }
    const tableRow = parseTableRow(line);
    if (tableRow) {
      flushParagraph();
      flushList();
      tableRows.push(tableRow);
      return;
    }
    flushList();
    flushTable();
    paragraph.push(trimmed);
  });

  if (inCodeBlock) {
    flushCodeBlock();
  }
  flushParagraph();
  flushList();
  flushTable();
  return html.join("");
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

const OBJECTIVE_EVAL_TYPES = ["single_choice", "multiple_choice", "true_false"];

function updateSelectionCount(nodeId, selectedCount, totalCount) {
  var counter = $("#" + nodeId);
  if (!counter) {
    return;
  }
  counter.textContent = "(" + selectedCount + "/" + totalCount + ")";
}

function getPagedItems(items, pageKey, pageSize) {
  var size = pageSize || 10;
  var totalPages = Math.max(1, Math.ceil(items.length / size));
  if (state[pageKey] > totalPages) {
    state[pageKey] = totalPages;
  }
  if (state[pageKey] < 1) {
    state[pageKey] = 1;
  }
  var startIndex = (state[pageKey] - 1) * size;
  return {
    items: items.slice(startIndex, startIndex + size),
    pageSize: size,
    totalPages: totalPages,
  };
}

function renderListPagination(containerId, totalItems, totalPages, pageKey, renderCallback) {
  var container = $("#" + containerId);
  if (!container) {
    return;
  }
  if (!totalItems) {
    container.innerHTML = "";
    return;
  }
  var pageSize = 10;
  var startItem = (state[pageKey] - 1) * pageSize + 1;
  var endItem = Math.min(totalItems, state[pageKey] * pageSize);
  container.innerHTML = `
    <span class="pagination-summary">第 ${escapeHtml(startItem)}-${escapeHtml(endItem)} 条，共 ${escapeHtml(totalItems)} 条</span>
    <div class="pagination-actions">
      <button type="button" class="ghost-button row-action-button" data-list-page="prev" ${state[pageKey] <= 1 ? "disabled" : ""}>上一页</button>
      <span class="meta-chip">${escapeHtml(state[pageKey])} / ${escapeHtml(totalPages)}</span>
      <label class="pagination-jump">
        <span>跳至</span>
        <input type="number" min="1" max="${escapeHtml(totalPages)}" value="${escapeHtml(state[pageKey])}" data-list-page-input>
      </label>
      <button type="button" class="ghost-button row-action-button" data-list-page-jump>跳转</button>
      <button type="button" class="ghost-button row-action-button" data-list-page="next" ${state[pageKey] >= totalPages ? "disabled" : ""}>下一页</button>
    </div>
  `;

  eachNode(container.querySelectorAll("[data-list-page]"), function(button) {
    button.addEventListener("click", function() {
      if (button.disabled) {
        return;
      }
      state[pageKey] += button.getAttribute("data-list-page") === "next" ? 1 : -1;
      renderCallback();
    });
  });

  var jumpInput = container.querySelector("[data-list-page-input]");
  var jumpButton = container.querySelector("[data-list-page-jump]");
  var jumpToPage = function() {
    var targetPage = Number(jumpInput ? jumpInput.value : "");
    if (!Number.isInteger(targetPage) || targetPage < 1 || targetPage > totalPages) {
      showToast("页码超出范围，请输入 1 到 " + totalPages + " 之间的整数。", true);
      if (jumpInput) {
        jumpInput.value = String(state[pageKey]);
      }
      return;
    }
    if (targetPage === state[pageKey]) {
      return;
    }
    state[pageKey] = targetPage;
    renderCallback();
  };
  if (jumpButton) {
    jumpButton.addEventListener("click", jumpToPage);
  }
  if (jumpInput) {
    jumpInput.addEventListener("keydown", function(event) {
      if (event.key === "Enter") {
        event.preventDefault();
        jumpToPage();
      }
    });
  }
}

function updateFileSelectionUi() {
  updateSelectionCount("file-list-count", state.selectedFileIds.size, state.fileTotal);
}

function updateChunkSelectionUi() {
  var pageSize = 10;
  var totalPages = Math.max(1, Math.ceil(state.chunkTotal / pageSize));
  updateSelectionCount("chunk-list-count", state.selectedChunkIds.size, state.chunkTotal);
  renderChunkPagination(state.chunkTotal, totalPages, pageSize, state.chunks);
}

function updateQuestionSelectionUi() {
  updateSelectionCount("qa-list-count", state.selectedQuestionIds.size, state.questionTotal);
}

function updateEvalSelectionUi() {
  updateSelectionCount("eval-list-count", state.selectedEvalIds.size, state.evalTotal);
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
  const paged = getPagedItems(tasks, "taskPage", 10);
  if (!tasks.length) {
    container.className = "table-list empty-state";
    container.textContent = "暂无任务。";
    renderListPagination("task-pagination", 0, paged.totalPages, "taskPage", function() { renderTasks(tasks); });
    return;
  }

  container.className = "table-list";
  container.innerHTML = paged.items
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
  renderListPagination("task-pagination", tasks.length, paged.totalPages, "taskPage", function() { renderTasks(tasks); });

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
  state.fileTotal = items.length;
  const availableIds = new Set(items.map((item) => item.id));
  state.selectedFileIds = filterSelectedIds(state.selectedFileIds, availableIds);
  updateFileSelectionUi();
  const paged = getPagedItems(items, "filePage", 10);

  renderSimpleRows(
    "#file-list",
    paged.items,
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
  renderListPagination("file-pagination", items.length, paged.totalPages, "filePage", function() { renderFiles(items); });

  eachNode(document.querySelectorAll("[data-file-id]"), function(checkbox) {
    checkbox.addEventListener("change", () => {
      const fileId = Number(checkbox.getAttribute("data-file-id"));
      if (checkbox.checked) {
        state.selectedFileIds.add(fileId);
      } else {
        state.selectedFileIds.delete(fileId);
      }
      updateFileSelectionUi();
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
  state.chunks = items;
  state.chunkTotal = items.length;
  const availableIds = new Set(items.map((item) => item.id));
  state.selectedChunkIds = filterSelectedIds(state.selectedChunkIds, availableIds);
  if (state.expandedChunkId !== null && !availableIds.has(state.expandedChunkId)) {
    state.expandedChunkId = null;
  }
  const pageSize = 10;
  const totalPages = Math.max(1, Math.ceil(items.length / pageSize));
  if (state.chunkPage > totalPages) {
    state.chunkPage = totalPages;
  }
  if (state.chunkPage < 1) {
    state.chunkPage = 1;
  }
  const startIndex = (state.chunkPage - 1) * pageSize;
  const pageItems = items.slice(startIndex, startIndex + pageSize);
  updateSelectionCount("chunk-list-count", state.selectedChunkIds.size, items.length);

  renderSimpleRows(
    "#chunk-list",
    pageItems,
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
  renderChunkPagination(items.length, totalPages, pageSize, items);

  eachNode(document.querySelectorAll("[data-chunk-id]"), function(checkbox) {
    checkbox.addEventListener("change", () => {
      const chunkId = Number(checkbox.getAttribute("data-chunk-id"));
      if (checkbox.checked) {
        state.selectedChunkIds.add(chunkId);
      } else {
        state.selectedChunkIds.delete(chunkId);
      }
      updateChunkSelectionUi();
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

function renderChunkPagination(totalItems, totalPages, pageSize, allItems) {
  const container = $("#chunk-pagination");
  if (!container) {
    return;
  }
  if (!totalItems) {
    container.innerHTML = "";
    return;
  }
  const startItem = (state.chunkPage - 1) * pageSize + 1;
  const endItem = Math.min(totalItems, state.chunkPage * pageSize);
  container.innerHTML = `
    <span class="pagination-summary">第 ${escapeHtml(startItem)}-${escapeHtml(endItem)} 条，共 ${escapeHtml(totalItems)} 条；已选 ${escapeHtml(state.selectedChunkIds.size)} 个分块</span>
    <div class="pagination-actions">
      <button type="button" class="ghost-button row-action-button" data-chunk-page="prev" ${state.chunkPage <= 1 ? "disabled" : ""}>上一页</button>
      <span class="meta-chip">${escapeHtml(state.chunkPage)} / ${escapeHtml(totalPages)}</span>
      <label class="pagination-jump">
        <span>跳至</span>
        <input type="number" min="1" max="${escapeHtml(totalPages)}" value="${escapeHtml(state.chunkPage)}" data-chunk-page-input>
      </label>
      <button type="button" class="ghost-button row-action-button" data-chunk-page-jump>跳转</button>
      <button type="button" class="ghost-button row-action-button" data-chunk-page="next" ${state.chunkPage >= totalPages ? "disabled" : ""}>下一页</button>
    </div>
  `;

  eachNode(container.querySelectorAll("[data-chunk-page]"), function(button) {
    button.addEventListener("click", function() {
      if (button.disabled) {
        return;
      }
      const direction = button.getAttribute("data-chunk-page");
      state.chunkPage += direction === "next" ? 1 : -1;
      renderChunks(allItems);
    });
  });

  const jumpInput = container.querySelector("[data-chunk-page-input]");
  const jumpButton = container.querySelector("[data-chunk-page-jump]");
  const jumpToPage = function() {
    const targetPage = Number(jumpInput ? jumpInput.value : "");
    if (!Number.isInteger(targetPage) || targetPage < 1 || targetPage > totalPages) {
      showToast("页码超出范围，请输入 1 到 " + totalPages + " 之间的整数。", true);
      if (jumpInput) {
        jumpInput.value = String(state.chunkPage);
      }
      return;
    }
    if (targetPage === state.chunkPage) {
      return;
    }
    state.chunkPage = targetPage;
    renderChunks(allItems);
  };
  if (jumpButton) {
    jumpButton.addEventListener("click", jumpToPage);
  }
  if (jumpInput) {
    jumpInput.addEventListener("keydown", function(event) {
      if (event.key === "Enter") {
        event.preventDefault();
        jumpToPage();
      }
    });
  }
}

function renderQa(questions, datasets) {
  state.datasets = datasets;
  state.questionTotal = questions.length;
  const datasetMap = new Map(datasets.map((item) => [item.question_id, item]));
  const availableIds = new Set(questions.map((item) => item.id));
  state.selectedQuestionIds = filterSelectedIds(state.selectedQuestionIds, availableIds);
  updateQuestionSelectionUi();
  const paged = getPagedItems(questions, "qaPage", 10);
  renderSimpleRows(
    "#qa-list",
    paged.items,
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
  renderListPagination("qa-pagination", questions.length, paged.totalPages, "qaPage", function() { renderQa(questions, datasets); });

  eachNode(document.querySelectorAll("[data-question-id]"), function(checkbox) {
    checkbox.addEventListener("change", () => {
      const questionId = Number(checkbox.getAttribute("data-question-id"));
      if (checkbox.checked) {
        state.selectedQuestionIds.add(questionId);
      } else {
        state.selectedQuestionIds.delete(questionId);
      }
      updateQuestionSelectionUi();
    });
  });
}

function renderEvalDatasets(items) {
  state.evalDatasets = items;
  const filteredItems = state.evalFilterType === "all"
    ? items
    : items.filter((item) => item.question_type === state.evalFilterType);
  state.evalTotal = filteredItems.length;
  const availableIds = new Set(filteredItems.map((item) => item.id));
  state.selectedEvalIds = filterSelectedIds(state.selectedEvalIds, availableIds);
  updateEvalSelectionUi();
  const paged = getPagedItems(filteredItems, "evalPage", 10);
  renderSimpleRows(
    "#eval-list",
    paged.items,
    (item) => {
      const options = Array.isArray(item.options) ? item.options : [];
      const correctAnswer = Array.isArray(item.correct_answer)
        ? item.correct_answer.join(", ")
        : item.correct_answer;
      const chunkLabel = item.chunk_id == null
        ? "导入题"
        : "分块 " + item.chunk_id;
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
                <span class="meta-chip">${escapeHtml(chunkLabel)}</span>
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
  renderListPagination("eval-pagination", filteredItems.length, paged.totalPages, "evalPage", function() { renderEvalDatasets(items); });

  eachNode(document.querySelectorAll("[data-eval-id]"), function(checkbox) {
    checkbox.addEventListener("change", () => {
      const evalId = Number(checkbox.getAttribute("data-eval-id"));
      if (checkbox.checked) {
        state.selectedEvalIds.add(evalId);
      } else {
        state.selectedEvalIds.delete(evalId);
      }
      updateEvalSelectionUi();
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

function objectiveEvalItems(items) {
  return items.filter(function(item) {
    return OBJECTIVE_EVAL_TYPES.indexOf(item.question_type) !== -1;
  });
}

function getQuestionBankFilteredItems(items) {
  const objectiveItems = objectiveEvalItems(items);
  if (state.questionBankFilterType === "all") {
    return objectiveItems;
  }
  return objectiveItems.filter(function(item) {
    return item.question_type === state.questionBankFilterType;
  });
}

function updateQuestionBankSelectedCount() {
  const counter = $("#question-bank-selected-count");
  if (!counter) {
    return;
  }
  counter.textContent = "已选 " + state.questionBankSelectedEvalIds.size + " 题";
}

function renderEvalModels(items) {
  state.evalModels = items;
  const paged = getPagedItems(items, "evalModelPage", 10);
  renderSimpleRows(
    "#eval-model-list",
    paged.items,
    (item) => `
      <article class="table-row">
        <header>
          <div class="task-title-line">
            <h3>${escapeHtml(item.name)}</h3>
            <span class="meta-chip">模型 ID ${escapeHtml(item.model_id)}</span>
            <span class="meta-chip">${item.api_key_set ? "已配置 Key" : "未配置 Key"}</span>
          </div>
          <button type="button" class="danger-button row-action-button" data-delete-eval-model-id="${escapeHtml(item.id)}">删除</button>
        </header>
        <p><strong>接口地址：</strong>${escapeHtml(item.endpoint)}</p>
      </article>
    `,
    "暂无模型。",
  );
  renderListPagination("eval-model-pagination", items.length, paged.totalPages, "evalModelPage", function() { renderEvalModels(items); });

  eachNode(document.querySelectorAll("[data-delete-eval-model-id]"), function(button) {
    button.addEventListener("click", function() {
      const modelId = Number(button.getAttribute("data-delete-eval-model-id"));
      const model = state.evalModels.find(function(item) { return item.id === modelId; });
      const label = model ? model.name : "该模型";
      if (!window.confirm("是否删除模型 " + label + "？")) {
        return;
      }
      requestJson(withProject(`/api/model-eval/models/${modelId}/delete`), {
        method: "POST",
      }).then(function() {
        showToast("模型已删除");
        return loadModelEval();
      }).catch(function(error) {
        showToast(error.message, true);
      });
    });
  });
}

function renderQuestionBanks(items) {
  state.questionBanks = items;
  const paged = getPagedItems(items, "questionBankListPage", 10);
  renderSimpleRows(
    "#question-bank-list",
    paged.items,
    (item) => {
      const summary = item.summary || {};
      const typeChips = OBJECTIVE_EVAL_TYPES.filter(function(questionType) {
        return Number(summary[questionType] || 0) > 0;
      }).map(function(questionType) {
        return `<span class="meta-chip">${escapeHtml(evalQuestionTypeLabel(questionType))} ${escapeHtml(summary[questionType])}</span>`;
      }).join("");
      return `
        <article class="table-row clickable-row" data-question-bank-id="${escapeHtml(item.id)}">
          <header>
            <div class="task-title-line">
              <h3>${escapeHtml(item.name)}</h3>
              <span class="meta-chip">总题数 ${escapeHtml(summary.total || 0)}</span>
            </div>
            <button type="button" class="danger-button row-action-button" data-delete-question-bank-id="${escapeHtml(item.id)}">删除</button>
          </header>
          <div class="row-meta">
            ${typeChips || "<span class=\"meta-chip\">暂无题目</span>"}
          </div>
        </article>
      `;
    },
    "暂无题库。",
  );
  renderListPagination("question-bank-list-pagination", items.length, paged.totalPages, "questionBankListPage", function() { renderQuestionBanks(items); });

  eachNode(document.querySelectorAll("[data-question-bank-id]"), function(row) {
    row.addEventListener("click", function(event) {
      if (event.target.closest("button")) {
        return;
      }
      openQuestionBankDetail(Number(row.getAttribute("data-question-bank-id"))).catch(function(error) {
        showToast(error.message, true);
      });
    });
  });

  eachNode(document.querySelectorAll("[data-delete-question-bank-id]"), function(button) {
    button.addEventListener("click", function() {
      const bankId = Number(button.getAttribute("data-delete-question-bank-id"));
      const bank = state.questionBanks.find(function(item) { return item.id === bankId; });
      const label = bank ? bank.name : "该题库";
      if (!window.confirm("是否删除题库 " + label + "？")) {
        return;
      }
      requestJson(withProject(`/api/model-eval/question-banks/${bankId}/delete`), {
        method: "POST",
      }).then(function() {
        showToast("题库已删除");
        return loadModelEval();
      }).catch(function(error) {
        showToast(error.message, true);
      });
    });
  });
}

function questionBankDetailItems() {
  const detail = state.questionBankDetail || {};
  const questions = detail.questions || [];
  if (state.questionBankDetailFilterType === "all") {
    return questions;
  }
  return questions.filter(function(item) {
    return item.question_type === state.questionBankDetailFilterType;
  });
}

function renderQuestionBankDetail(detail) {
  state.questionBankDetail = detail;
  const container = $("#question-bank-detail");
  if (!container) {
    return;
  }
  const summary = detail.summary || {};
  const questions = detail.questions || [];
  const availableTypes = OBJECTIVE_EVAL_TYPES.filter(function(questionType) {
    return Number(summary[questionType] || 0) > 0;
  });
  if (state.questionBankDetailFilterType !== "all" && availableTypes.indexOf(state.questionBankDetailFilterType) === -1) {
    state.questionBankDetailFilterType = "all";
  }
  const filteredItems = questionBankDetailItems();
  const paged = getPagedItems(filteredItems, "questionBankDetailPage", 10);
  const filterButtons = [
    `<button type="button" class="tab-button ${state.questionBankDetailFilterType === "all" ? "active" : ""}" data-question-bank-detail-filter="all">全部 ${escapeHtml(questions.length)}</button>`,
  ].concat(availableTypes.map(function(questionType) {
    return `<button type="button" class="tab-button ${state.questionBankDetailFilterType === questionType ? "active" : ""}" data-question-bank-detail-filter="${escapeHtml(questionType)}">${escapeHtml(evalQuestionTypeLabel(questionType))} ${escapeHtml(summary[questionType] || 0)}</button>`;
  })).join("");
  const cards = paged.items.map(function(item) {
    const options = Array.isArray(item.options) ? item.options : [];
    const correctAnswer = Array.isArray(item.correct_answer) ? item.correct_answer.join(", ") : item.correct_answer;
    const chunkLabel = item.chunk_id == null ? "导入题" : "分块 " + item.chunk_id;
    return `
      <article class="table-row file-row compact-row">
        <div class="file-content">
          <header>
            <div class="task-title-line">
              <h3>${escapeHtml(evalQuestionTypeLabel(item.question_type))} #${escapeHtml(item.id)}</h3>
              <div class="row-meta">
                <span class="meta-chip">${escapeHtml(chunkLabel)}</span>
                <span class="meta-chip">序号 ${escapeHtml(item.question_index)}</span>
              </div>
            </div>
          </header>
          <p><strong>题目：</strong>${escapeHtml(item.question)}</p>
          ${options.length ? `<p><strong>选项：</strong>${options.map((option, index) => `${String.fromCharCode(65 + index)}. ${escapeHtml(option)}`).join(" / ")}</p>` : ""}
          <p><strong>标准答案：</strong>${escapeHtml(correctAnswer)}</p>
          ${item.tags ? `<p><strong>标签：</strong>${escapeHtml(item.tags)}</p>` : ""}
          ${item.note ? `<p><strong>备注：</strong>${escapeHtml(item.note)}</p>` : ""}
        </div>
      </article>
    `;
  }).join("");

  container.innerHTML = `
    <section class="detail-summary">
      <div class="score-block">
        <span>总题数</span>
        <strong>${escapeHtml(summary.total || questions.length || 0)}</strong>
      </div>
      <div class="detail-meta-grid">
        <div class="meta-item"><label>题库名称</label><strong>${escapeHtml(detail.name || "未命名题库")}</strong></div>
        <div class="meta-item"><label>创建时间</label><strong>${escapeHtml(detail.created_at || "未知")}</strong></div>
      </div>
    </section>
    <div class="question-bank-filter-bar detail-filter-bar">
      <div class="question-bank-filter-actions">${filterButtons}</div>
    </div>
    <div class="table-list">${cards || "<div class=\"empty-state\">当前分类暂无题目。</div>"}</div>
    <div id="question-bank-detail-pagination" class="pagination-bar"></div>
  `;
  renderListPagination(
    "question-bank-detail-pagination",
    filteredItems.length,
    paged.totalPages,
    "questionBankDetailPage",
    function() { renderQuestionBankDetail(state.questionBankDetail || detail); },
  );
  eachNode(document.querySelectorAll("[data-question-bank-detail-filter]"), function(button) {
    button.addEventListener("click", function() {
      state.questionBankDetailFilterType = button.getAttribute("data-question-bank-detail-filter") || "all";
      state.questionBankDetailPage = 1;
      renderQuestionBankDetail(state.questionBankDetail || detail);
    });
  });
}

async function openQuestionBankDetail(bankId, preserveState) {
  state.activeQuestionBankId = bankId;
  if (!preserveState) {
    state.questionBankDetailFilterType = "all";
    state.questionBankDetailPage = 1;
  }
  const listPanel = $("#question-bank-list-panel");
  const detailPanel = $("#question-bank-detail-panel");
  if (listPanel) { listPanel.classList.add("hidden"); }
  if (detailPanel) { detailPanel.classList.remove("hidden"); }
  const payload = await requestJson(withProject(`/api/model-eval/question-banks/${bankId}`));
  renderQuestionBankDetail(payload.data || {});
}

function closeQuestionBankDetail() {
  state.activeQuestionBankId = null;
  state.questionBankDetail = null;
  const listPanel = $("#question-bank-list-panel");
  const detailPanel = $("#question-bank-detail-panel");
  if (listPanel) { listPanel.classList.remove("hidden"); }
  if (detailPanel) { detailPanel.classList.add("hidden"); }
}

function renderQuestionBankPicker(items) {
  const objectiveItems = objectiveEvalItems(items);
  const availableIds = new Set(objectiveItems.map((item) => item.id));
  state.questionBankSelectedEvalIds = filterSelectedIds(state.questionBankSelectedEvalIds, availableIds);
  const filteredItems = getQuestionBankFilteredItems(items);
  const pageSize = 10;
  const totalPages = Math.max(1, Math.ceil(filteredItems.length / pageSize));
  if (state.questionBankPage > totalPages) {
    state.questionBankPage = totalPages;
  }
  if (state.questionBankPage < 1) {
    state.questionBankPage = 1;
  }
  const startIndex = (state.questionBankPage - 1) * pageSize;
  const pageItems = filteredItems.slice(startIndex, startIndex + pageSize);
  state.questionBankCurrentPageEvalIds = pageItems.map(function(item) { return item.id; });

  eachNode(document.querySelectorAll("[data-question-bank-filter]"), function(button) {
    button.classList.toggle("active", button.getAttribute("data-question-bank-filter") === state.questionBankFilterType);
  });
  updateQuestionBankSelectedCount();

  renderSimpleRows(
    "#question-bank-question-list",
    pageItems,
    (item) => {
      const options = Array.isArray(item.options) ? item.options : [];
      const correctAnswer = Array.isArray(item.correct_answer) ? item.correct_answer.join(", ") : item.correct_answer;
      return `
        <article class="table-row file-row compact-row">
          <div class="file-checkbox">
            <input
              type="checkbox"
              data-bank-eval-id="${escapeHtml(item.id)}"
              ${state.questionBankSelectedEvalIds.has(item.id) ? "checked" : ""}
            >
          </div>
          <div class="file-content">
            <header>
              <div class="task-title-line">
                <h3>${escapeHtml(evalQuestionTypeLabel(item.question_type))} #${escapeHtml(item.id)}</h3>
                <span class="meta-chip">分块 ${escapeHtml(item.chunk_id)}</span>
              </div>
            </header>
            <p><strong>题目：</strong>${escapeHtml(item.question)}</p>
            ${options.length ? `<p><strong>选项：</strong>${options.map((option, index) => `${String.fromCharCode(65 + index)}. ${escapeHtml(option)}`).join(" / ")}</p>` : ""}
            <p><strong>标准答案：</strong>${escapeHtml(correctAnswer)}</p>
          </div>
        </article>
      `;
    },
    "暂无可选题目。",
  );
  renderQuestionBankPagination(filteredItems.length, totalPages, pageSize);

  eachNode(document.querySelectorAll("[data-bank-eval-id]"), function(checkbox) {
    checkbox.addEventListener("change", function() {
      const itemId = Number(checkbox.getAttribute("data-bank-eval-id"));
      if (checkbox.checked) {
        state.questionBankSelectedEvalIds.add(itemId);
      } else {
        state.questionBankSelectedEvalIds.delete(itemId);
      }
      renderQuestionBankPicker(state.evalDatasets);
    });
  });
}

function renderQuestionBankPagination(totalItems, totalPages, pageSize) {
  const container = $("#question-bank-pagination");
  if (!container) {
    return;
  }
  if (!totalItems) {
    container.innerHTML = "";
    return;
  }
  const startItem = (state.questionBankPage - 1) * pageSize + 1;
  const endItem = Math.min(totalItems, state.questionBankPage * pageSize);
  container.innerHTML = `
    <span class="pagination-summary">第 ${escapeHtml(startItem)}-${escapeHtml(endItem)} 条，共 ${escapeHtml(totalItems)} 条</span>
    <div class="pagination-actions">
      <button type="button" class="ghost-button row-action-button" data-question-bank-page="prev" ${state.questionBankPage <= 1 ? "disabled" : ""}>上一页</button>
      <span class="meta-chip">${escapeHtml(state.questionBankPage)} / ${escapeHtml(totalPages)}</span>
      <label class="pagination-jump">
        <span>跳至</span>
        <input type="number" min="1" max="${escapeHtml(totalPages)}" value="${escapeHtml(state.questionBankPage)}" data-question-bank-page-input>
      </label>
      <button type="button" class="ghost-button row-action-button" data-question-bank-page-jump>跳转</button>
      <button type="button" class="ghost-button row-action-button" data-question-bank-page="next" ${state.questionBankPage >= totalPages ? "disabled" : ""}>下一页</button>
    </div>
  `;

  eachNode(container.querySelectorAll("[data-question-bank-page]"), function(button) {
    button.addEventListener("click", function() {
      if (button.disabled) {
        return;
      }
      const direction = button.getAttribute("data-question-bank-page");
      state.questionBankPage += direction === "next" ? 1 : -1;
      renderQuestionBankPicker(state.evalDatasets);
    });
  });

  const jumpInput = container.querySelector("[data-question-bank-page-input]");
  const jumpButton = container.querySelector("[data-question-bank-page-jump]");
  const jumpToPage = function() {
    const targetPage = Number(jumpInput ? jumpInput.value : "");
    if (!Number.isInteger(targetPage) || targetPage < 1 || targetPage > totalPages) {
      showToast("页码超出范围，请输入 1 到 " + totalPages + " 之间的整数。", true);
      if (jumpInput) {
        jumpInput.value = String(state.questionBankPage);
      }
      return;
    }
    if (targetPage === state.questionBankPage) {
      return;
    }
    state.questionBankPage = targetPage;
    renderQuestionBankPicker(state.evalDatasets);
  };
  if (jumpButton) {
    jumpButton.addEventListener("click", jumpToPage);
  }
  if (jumpInput) {
    jumpInput.addEventListener("keydown", function(event) {
      if (event.key === "Enter") {
        event.preventDefault();
        jumpToPage();
      }
    });
  }
}

function renderModelEvalTasks(items) {
  state.modelEvalTasks = items;
  const paged = getPagedItems(items, "modelEvalTaskPage", 10);
  renderSimpleRows(
    "#model-eval-task-list",
    paged.items,
    (item) => `
      <article class="table-row clickable-row" data-model-eval-task-id="${escapeHtml(item.id)}">
        <header>
          <div class="task-title-line">
            <h3>评测任务 #${escapeHtml(item.id)}</h3>
            <span class="status-pill ${statusClass(item.status)}">${escapeHtml(statusLabel(item.status))}</span>
            <span class="meta-chip">进度 ${escapeHtml(item.progress_current)}/${escapeHtml(item.progress_total)}</span>
            ${item.score == null ? "" : `<span class="meta-chip meta-chip-success">得分 ${escapeHtml(item.score)}</span>`}
          </div>
        </header>
        <p><strong>模型：</strong>${escapeHtml(item.model_name || "未知")} <strong>题库：</strong>${escapeHtml(item.bank_name || "未知")}</p>
        ${
          item.total_questions
            ? `<p><strong>正确：</strong>${escapeHtml(item.correct_questions || 0)} / ${escapeHtml(item.total_questions)}</p>`
            : ""
        }
        ${item.error ? `<p class="form-hint error">${escapeHtml(item.error)}</p>` : ""}
      </article>
    `,
    "暂无评测任务。",
  );
  renderListPagination("model-eval-task-pagination", items.length, paged.totalPages, "modelEvalTaskPage", function() { renderModelEvalTasks(items); });

  eachNode(document.querySelectorAll("[data-model-eval-task-id]"), function(row) {
    row.addEventListener("click", function() {
      const taskId = Number(row.getAttribute("data-model-eval-task-id"));
      openModelEvalTaskDetail(taskId).catch(function(error) { showToast(error.message, true); });
    });
  });
}

function renderModelEvalTaskDetail(payload) {
  const data = payload || {};
  const status = $("#model-eval-detail-status");
  const container = $("#model-eval-task-detail");
  if (!container) {
    return;
  }
  if (status) {
    status.textContent = statusLabel(data.status);
    status.className = "status-pill " + statusClass(data.status);
  }
  const byType = data.by_type || {};
  const typeRows = ["single_choice", "multiple_choice", "true_false"].map(function(questionType) {
    const item = byType[questionType] || { total: 0, correct: 0 };
    return `
      <article class="metric-card">
        <strong>${escapeHtml(item.correct || 0)}/${escapeHtml(item.total || 0)}</strong>
        <span>${escapeHtml(evalQuestionTypeLabel(questionType))}</span>
      </article>
    `;
  }).join("");
  const itemRows = (data.items || []).map(function(item) {
    const question = item.question || {};
    const options = Array.isArray(question.options) ? question.options : [];
    const correctAnswer = Array.isArray(question.correct_answer) ? question.correct_answer.join(", ") : question.correct_answer;
    return `
      <article class="table-row">
        <header>
          <div class="task-title-line">
            <h3>${escapeHtml(evalQuestionTypeLabel(question.question_type))} #${escapeHtml(question.id)}</h3>
            <span class="status-pill ${item.is_correct ? "success" : "danger"}">${item.is_correct ? "正确" : "错误"}</span>
            <span class="meta-chip">得分 ${escapeHtml(item.score)}</span>
          </div>
        </header>
        <p><strong>题目：</strong>${escapeHtml(question.question)}</p>
        ${options.length ? `<p><strong>选项：</strong>${options.map((option, index) => `${String.fromCharCode(65 + index)}. ${escapeHtml(option)}`).join(" / ")}</p>` : ""}
        <p><strong>模型回答：</strong>${escapeHtml(item.model_answer || item.error_message || "暂无")}</p>
        <p><strong>标准答案：</strong>${escapeHtml(correctAnswer)}</p>
      </article>
    `;
  }).join("");
  const summaryTask = data.summary_task || null;
  const summaryGenerating = summaryTask && (summaryTask.status === "pending" || summaryTask.status === "running");
  const canGenerateSummary = data.status === "completed" && !summaryGenerating;
  const summaryHtml = data.summary
    ? `
      <section class="eval-summary-box">
        <div class="summary-meta">生成时间：${escapeHtml(data.summary_generated_at || "未知")}</div>
        <div class="summary-content">${renderMarkdown(data.summary)}</div>
      </section>
    `
    : `
      <section class="subtle-box">
        ${summaryGenerating ? "总结生成中，请稍后刷新查看。" : "暂无评测总结。"}
        ${summaryTask && summaryTask.status === "failed" ? `<div class="form-hint error">总结生成失败：${escapeHtml(summaryTask.error || "未知错误")}</div>` : ""}
      </section>
    `;

  container.innerHTML = `
    <section class="detail-summary">
      <div class="score-block">
        <strong>${escapeHtml(data.score == null ? 0 : data.score)}</strong>
        <span>总分 / 100</span>
      </div>
      <div class="metric-grid detail-metrics">
        <article class="metric-card">
          <strong>${escapeHtml(data.total_questions || 0)}</strong>
          <span>总题数</span>
        </article>
        <article class="metric-card">
          <strong>${escapeHtml(data.correct_questions || 0)}</strong>
          <span>正确题数</span>
        </article>
        ${typeRows}
      </div>
    </section>
    <div class="detail-action-row">
      <div class="subtle-box">模型：${escapeHtml(data.model_name || "未知")}；题库：${escapeHtml(data.bank_name || "未知")}</div>
      ${data.summary ? `<button type="button" id="export-model-eval-summary" class="ghost-button">导出总结</button>` : ""}
      <button type="button" id="generate-model-eval-summary" class="primary-button" ${canGenerateSummary ? "" : "disabled"}>
        ${summaryGenerating ? "总结生成中" : data.summary ? "重新生成总结" : "生成总结"}
      </button>
    </div>
    ${summaryHtml}
    <div class="table-list">${itemRows || "<div class=\"empty-state\">暂无结果。</div>"}</div>
  `;
  const summaryButton = $("#generate-model-eval-summary");
  if (summaryButton) {
    summaryButton.addEventListener("click", function() {
      generateModelEvalSummary(data.id).catch(function(error) { showToast(error.message, true); });
    });
  }
  const exportSummaryButton = $("#export-model-eval-summary");
  if (exportSummaryButton) {
    exportSummaryButton.addEventListener("click", function() {
      exportModelEvalSummary(data.id).catch(function(error) { showToast(error.message, true); });
    });
  }
}

function setModelEvalTab(tabName) {
  state.activeModelEvalTab = tabName;
  eachNode(document.querySelectorAll("[data-model-eval-tab]"), function(button) {
    button.classList.toggle("active", button.getAttribute("data-model-eval-tab") === tabName);
  });
  eachNode(document.querySelectorAll(".model-eval-tab-panel"), function(panel) {
    panel.classList.add("hidden");
  });
  const panel = $("#model-eval-tab-" + tabName);
  if (panel) {
    panel.classList.remove("hidden");
  }
}

function openModal(id) {
  const modal = $("#" + id);
  if (modal) {
    modal.hidden = false;
  }
}

function closeModal(id) {
  const modal = $("#" + id);
  if (modal) {
    modal.hidden = true;
  }
}

async function openEvalImportHelp() {
  const content = $("#eval-import-help-content");
  openModal("eval-import-help-modal");
  if (!content) {
    return;
  }
  if (state.evalImportHelpMarkdown) {
    content.innerHTML = renderMarkdown(state.evalImportHelpMarkdown);
    return;
  }
  content.textContent = "正在加载帮助文档...";
  const payload = await requestJson(withProject("/api/eval-datasets/import/help"));
  state.evalImportHelpMarkdown = payload.data && payload.data.markdown ? payload.data.markdown : "";
  content.innerHTML = renderMarkdown(state.evalImportHelpMarkdown || "帮助文档为空。");
}

async function openModelEvalTaskDetail(taskId) {
  state.activeModelEvalTaskId = taskId;
  const listPanel = $("#model-eval-task-list-panel");
  const detailPanel = $("#model-eval-task-detail-panel");
  if (listPanel) { listPanel.classList.add("hidden"); }
  if (detailPanel) { detailPanel.classList.remove("hidden"); }
  const payload = await requestJson(withProject(`/api/model-eval/tasks/${taskId}`));
  renderModelEvalTaskDetail(payload.data || {});
}

async function generateModelEvalSummary(taskId) {
  if (!taskId) {
    throw new Error("任务 ID 缺失。");
  }
  const payload = await requestJson(withProject(`/api/model-eval/tasks/${taskId}/summary`), {
    method: "POST",
    body: JSON.stringify({}),
  });
  const summaryTaskId = payload.data && payload.data.task_id ? payload.data.task_id : "";
  showToast(summaryTaskId ? "已创建总结生成任务 #" + summaryTaskId : "已创建总结生成任务");
  await openModelEvalTaskDetail(taskId);
}

async function exportModelEvalSummary(taskId) {
  if (!taskId) {
    throw new Error("任务 ID 缺失。");
  }
  await window.EasyDatasetAuth.download(withProject(`/api/model-eval/tasks/${taskId}/summary/download`));
  showToast("已开始下载评测总结");
}

function closeModelEvalTaskDetail() {
  state.activeModelEvalTaskId = null;
  const listPanel = $("#model-eval-task-list-panel");
  const detailPanel = $("#model-eval-task-detail-panel");
  if (listPanel) { listPanel.classList.remove("hidden"); }
  if (detailPanel) { detailPanel.classList.add("hidden"); }
}

async function loadModelEval() {
  const [modelsPayload, banksPayload, tasksPayload, evalPayload] = await Promise.all([
    requestJson(withProject("/api/model-eval/models")),
    requestJson(withProject("/api/model-eval/question-banks")),
    requestJson(withProject("/api/model-eval/tasks")),
    requestJson(withProject("/api/eval-datasets")),
  ]);
  renderEvalModels(modelsPayload.data || []);
  renderQuestionBanks(banksPayload.data || []);
  renderModelEvalTasks(tasksPayload.data || []);
  state.evalDatasets = evalPayload.data || [];
  renderQuestionBankPicker(state.evalDatasets);
  if (state.activeQuestionBankId) {
    await openQuestionBankDetail(state.activeQuestionBankId, true);
  }
  if (state.activeModelEvalTaskId) {
    await openModelEvalTaskDetail(state.activeModelEvalTaskId);
  }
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
    "model-eval": () => Promise.all([loadModelEval()]),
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
    updateFileSelectionUi();
  }); }

  el = $("#clear-all-files");
  if (el) { el.addEventListener("click", function() {
    clearSelections("[data-file-id]", state.selectedFileIds, "data-file-id");
    updateFileSelectionUi();
  }); }

  el = $("#select-all-chunks");
  if (el) { el.addEventListener("click", function() {
    eachNode(document.querySelectorAll("[data-chunk-id]"), function(checkbox) {
      checkbox.checked = true;
      state.selectedChunkIds.add(Number(checkbox.getAttribute("data-chunk-id")));
    });
    updateChunkSelectionUi();
  }); }

  el = $("#clear-all-chunks");
  if (el) { el.addEventListener("click", function() {
    clearSelections("[data-chunk-id]", state.selectedChunkIds, "data-chunk-id");
    updateChunkSelectionUi();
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
    updateQuestionSelectionUi();
  }); }

  el = $("#clear-all-qa");
  if (el) { el.addEventListener("click", function() {
    clearSelections("[data-question-id]", state.selectedQuestionIds, "data-question-id");
    updateQuestionSelectionUi();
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
    updateEvalSelectionUi();
  }); }

  el = $("#clear-all-evals");
  if (el) { el.addEventListener("click", function() {
    clearSelections("[data-eval-id]", state.selectedEvalIds, "data-eval-id");
    updateEvalSelectionUi();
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
        state.evalPage = 1;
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

  el = $("#open-import-evals");
  if (el) { el.addEventListener("click", function() {
    openModal("eval-import-modal");
  }); }

  el = $("#open-eval-import-help");
  if (el) { el.addEventListener("click", function() {
    openEvalImportHelp().catch(function(error) {
      showToast(error.message, true);
    });
  }); }

  eachNode(document.querySelectorAll("[data-model-eval-tab]"), function(button) {
    button.addEventListener("click", function() {
      setModelEvalTab(button.getAttribute("data-model-eval-tab") || "models");
    });
  });

  eachNode(document.querySelectorAll("[data-close-modal]"), function(button) {
    button.addEventListener("click", function() {
      closeModal(button.getAttribute("data-close-modal"));
    });
  });

  eachNode(document.querySelectorAll("[data-question-bank-filter]"), function(button) {
    button.addEventListener("click", function() {
      state.questionBankFilterType = button.getAttribute("data-question-bank-filter") || "all";
      state.questionBankPage = 1;
      renderQuestionBankPicker(state.evalDatasets);
    });
  });

  el = $("#open-add-eval-model");
  if (el) { el.addEventListener("click", function() {
    openModal("eval-model-modal");
  }); }

  el = $("#open-add-question-bank");
  if (el) { el.addEventListener("click", function() {
    state.questionBankSelectedEvalIds.clear();
    state.questionBankFilterType = "all";
    state.questionBankPage = 1;
    renderQuestionBankPicker(state.evalDatasets);
    openModal("question-bank-modal");
  }); }

  el = $("#select-all-question-bank-items");
  if (el) { el.addEventListener("click", function() {
    state.questionBankCurrentPageEvalIds.forEach(function(itemId) {
      state.questionBankSelectedEvalIds.add(itemId);
    });
    renderQuestionBankPicker(state.evalDatasets);
  }); }

  el = $("#clear-all-question-bank-items");
  if (el) { el.addEventListener("click", function() {
    state.questionBankCurrentPageEvalIds.forEach(function(itemId) {
      state.questionBankSelectedEvalIds.delete(itemId);
    });
    renderQuestionBankPicker(state.evalDatasets);
  }); }

  el = $("#back-question-bank-list");
  if (el) { el.addEventListener("click", function() {
    closeQuestionBankDetail();
  }); }

  el = $("#open-create-model-eval-task");
  if (el) { el.addEventListener("click", function() {
    const modelSelect = $("#model-eval-model-select");
    const bankSelect = $("#model-eval-bank-select");
    if (modelSelect) {
      modelSelect.innerHTML = state.evalModels.map(function(item) {
        return `<option value="${escapeHtml(item.id)}">${escapeHtml(item.name)} · ${escapeHtml(item.model_id)}</option>`;
      }).join("");
    }
    if (bankSelect) {
      bankSelect.innerHTML = state.questionBanks.map(function(item) {
        const summary = item.summary || {};
        return `<option value="${escapeHtml(item.id)}">${escapeHtml(item.name)} · ${escapeHtml(summary.total || 0)}题</option>`;
      }).join("");
    }
    openModal("model-eval-task-modal");
  }); }

  el = $("#back-model-eval-tasks");
  if (el) { el.addEventListener("click", function() {
    closeModelEvalTaskDetail();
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

  bindForm("#eval-import-form", function(formData) {
    var file = formData.get("file");
    if (!file || !file.name) {
      return Promise.reject(new Error("请选择要导入的 JSON 文件。"));
    }
    return requestJson(withProject("/api/eval-datasets/import"), {
      method: "POST",
      body: formData,
    }).then(function(payload) {
      var imported = payload.data && payload.data.imported ? payload.data.imported : 0;
      closeModal("eval-import-modal");
      var form = $("#eval-import-form");
      if (form) { form.reset(); }
      state.selectedEvalIds.clear();
      showToast("已导入 " + imported + " 道测试题");
    });
  });

  bindForm("#eval-model-form", function(formData) {
    return requestJson(withProject("/api/model-eval/models"), {
      method: "POST",
      body: JSON.stringify({
        name: String(formData.get("name") || ""),
        endpoint: String(formData.get("endpoint") || ""),
        model_id: String(formData.get("model_id") || ""),
        api_key: String(formData.get("api_key") || ""),
      }),
    }).then(function() {
      closeModal("eval-model-modal");
      var form = $("#eval-model-form");
      if (form) { form.reset(); }
      showToast("模型已添加");
    });
  });

  bindForm("#question-bank-form", function(formData) {
    if (!state.questionBankSelectedEvalIds.size) {
      return Promise.reject(new Error("请至少选择一道题。"));
    }
    return requestJson(withProject("/api/model-eval/question-banks"), {
      method: "POST",
      body: JSON.stringify({
        name: String(formData.get("name") || ""),
        eval_dataset_ids: setToArray(state.questionBankSelectedEvalIds),
      }),
    }).then(function() {
      state.questionBankSelectedEvalIds.clear();
      closeModal("question-bank-modal");
      var form = $("#question-bank-form");
      if (form) { form.reset(); }
      showToast("题库已添加");
    });
  });

  bindForm("#model-eval-task-form", function(formData) {
    if (!state.evalModels.length) {
      return Promise.reject(new Error("请先配置评测模型。"));
    }
    if (!state.questionBanks.length) {
      return Promise.reject(new Error("请先配置题库。"));
    }
    return requestJson(withProject("/api/model-eval/tasks"), {
      method: "POST",
      body: JSON.stringify({
        model_id: Number(formData.get("model_id")),
        bank_id: Number(formData.get("bank_id")),
      }),
    }).then(function() {
      closeModal("model-eval-task-modal");
      showToast("已创建模型评测任务");
    });
  });

  loadCurrentSection().catch(function(error) { showToast(error.message, true); });
  state.autoRefreshTimer = window.setInterval(function() {
    if (document.body.dataset.consoleSection === "evals") {
      loadEvalDatasets().catch(function() {});
      return;
    }
    if (document.body.dataset.consoleSection === "model-eval") {
      loadModelEval().catch(function() {});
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
