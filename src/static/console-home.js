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
  return window.EasyDatasetAuth.fetchJson(url, options);
}

function renderProjectCards(projects) {
  const container = $("#project-card-container");
  if (!projects.length) {
    container.innerHTML = '<div class="empty-state">当前没有可用项目，请点击"新建项目"创建一个。</div>';
    return;
  }

  container.innerHTML = projects
    .map(
      (project) => `
        <article class="project-card">
          <div class="project-card-head">
            <div>
              <h3>${escapeHtml(project.name)}</h3>
            </div>
            <span class="status-pill ${project.llm_configured ? "success" : "warning"}">
              ${project.llm_configured ? "模型已配置" : "待配置模型"}
            </span>
          </div>
          <div class="project-metric-row">
            <article class="metric-card"><strong>${escapeHtml(project.imported_files)}</strong><span>导入文件</span></article>
            <article class="metric-card"><strong>${escapeHtml(project.chunks)}</strong><span>文本分块</span></article>
            <article class="metric-card"><strong>${escapeHtml(project.questions)}</strong><span>生成问题</span></article>
            <article class="metric-card"><strong>${escapeHtml(project.datasets)}</strong><span>问答结果</span></article>
          </div>
          <div class="form-actions">
            <a class="primary-button" href="/console/project/${encodeURIComponent(project.name)}/overview">进入项目</a>
          </div>
        </article>
      `,
    )
    .join("");
}

async function loadProjectCard() {
  try {
    const payload = await requestJson("/api/projects");
    renderProjectCards(payload.data || []);
  } catch (error) {
    showToast(error.message, true);
  }
}

function validateProjectName(name) {
  if (!name) {
    return { valid: false, message: "" };
  }
  if (name.length > 10) {
    return { valid: false, message: "项目名称不能超过 10 个字符" };
  }
  if (!/^[a-zA-Z0-9_]+$/.test(name)) {
    return { valid: false, message: "只能包含英文、数字和下划线" };
  }
  return { valid: true, message: "" };
}

function openNewProjectModal() {
  const modal = $("#new-project-modal");
  const input = $("#project-name-input");
  const hint = $("#project-name-hint");
  input.value = "";
  hint.textContent = "";
  hint.className = "form-hint";
  modal.hidden = false;
  input.focus();
}

function closeNewProjectModal() {
  $("#new-project-modal").hidden = true;
}

async function createProject(name) {
  const payload = await requestJson("/api/projects", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  return payload.data;
}

window.addEventListener("DOMContentLoaded", async () => {
  await window.EasyDatasetAuth.ensureUnlocked();

  $("#refresh-project-card").addEventListener("click", loadProjectCard);

  $("#new-project-btn").addEventListener("click", openNewProjectModal);
  $("#close-modal-btn").addEventListener("click", closeNewProjectModal);
  $("#cancel-new-project-btn").addEventListener("click", closeNewProjectModal);

  $("#new-project-modal").addEventListener("click", (e) => {
    if (e.target === $("#new-project-modal")) {
      closeNewProjectModal();
    }
  });

  const input = $("#project-name-input");
  const hint = $("#project-name-hint");

  input.addEventListener("input", () => {
    const result = validateProjectName(input.value);
    if (!input.value) {
      hint.textContent = "";
      hint.className = "form-hint";
    } else if (!result.valid) {
      hint.textContent = result.message;
      hint.className = "form-hint error";
    } else {
      hint.textContent = "名称可用";
      hint.className = "form-hint success";
    }
  });

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      $("#confirm-new-project-btn").click();
    }
  });

  $("#confirm-new-project-btn").addEventListener("click", async () => {
    const name = input.value.trim();
    const result = validateProjectName(name);
    if (!name) {
      hint.textContent = "请输入项目名称";
      hint.className = "form-hint error";
      return;
    }
    if (!result.valid) {
      hint.textContent = result.message;
      hint.className = "form-hint error";
      return;
    }

    const btn = $("#confirm-new-project-btn");
    btn.disabled = true;
    btn.textContent = "创建中...";

    try {
      await createProject(name);
      closeNewProjectModal();
      showToast("项目创建成功");
      await loadProjectCard();
    } catch (error) {
      showToast(error.message, true);
    } finally {
      btn.disabled = false;
      btn.textContent = "创建";
    }
  });
  loadProjectCard();
});
