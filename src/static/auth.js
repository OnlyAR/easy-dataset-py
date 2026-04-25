(function() {
  var TOKEN_KEY = "easydataset_web_token";
  var unlockPromise = null;

  function getToken() {
    return window.sessionStorage.getItem(TOKEN_KEY) || "";
  }

  function setToken(token) {
    if (token) {
      window.sessionStorage.setItem(TOKEN_KEY, token);
    } else {
      window.sessionStorage.removeItem(TOKEN_KEY);
    }
  }

  function mergeHeaders(headers) {
    var nextHeaders = Object.assign({}, headers || {});
    var token = getToken();
    if (token) {
      nextHeaders["X-EasyDataset-Auth"] = token;
    }
    return nextHeaders;
  }

  function $(selector) {
    return document.querySelector(selector);
  }

  function toggleOverlay(visible, message) {
    var overlay = $("#auth-overlay");
    var messageNode = $("#auth-message");
    if (!overlay) {
      return;
    }
    overlay.hidden = !visible;
    document.body.classList.toggle("auth-locked", visible);
    if (messageNode) {
      messageNode.textContent = message || "请输入网页密码后继续使用。";
    }
  }

  function prepareOverlay() {
    if (!$("#auth-overlay")) {
      return;
    }
    toggleOverlay(true, "正在检查网页密码...");
  }

  async function fetchJson(url, options) {
    var requestOptions = Object.assign({}, options || {});
    requestOptions.headers = mergeHeaders(requestOptions.headers);
    var response = await fetch(url, requestOptions);
    var payload = await response.json().catch(function() { return {}; });
    if (response.status === 401) {
      setToken("");
      await ensureUnlocked(true);
      return fetchJson(url, options);
    }
    if (!response.ok) {
      throw new Error(payload.error || payload.status || "请求失败");
    }
    return payload;
  }

  async function getAuthStatus() {
    var response = await fetch("/api/auth/status", { headers: mergeHeaders() });
    var payload = await response.json().catch(function() { return {}; });
    if (!response.ok) {
      throw new Error(payload.error || "认证状态检查失败");
    }
    return payload.data || { password_required: false, authenticated: true };
  }

  async function login(password) {
    var response = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password: password }),
    });
    var payload = await response.json().catch(function() { return {}; });
    if (!response.ok) {
      throw new Error(payload.error || "登录失败");
    }
    return payload.data || {};
  }

  async function ensureUnlocked(forcePrompt) {
    if (unlockPromise) {
      return unlockPromise;
    }
    unlockPromise = (async function() {
      var status = await getAuthStatus();
      if (!status.password_required || (status.authenticated && !forcePrompt)) {
        toggleOverlay(false);
        return;
      }

      toggleOverlay(true, forcePrompt ? "当前会话已失效，请重新输入网页密码。" : "请输入网页密码后继续使用。");
      var form = $("#auth-form");
      var input = $("#auth-password-input");
      var errorNode = $("#auth-error");
      var submitButton = $("#auth-submit");
      if (!form || !input || !submitButton) {
        throw new Error("密码输入面板缺失。");
      }

      await new Promise(function(resolve) {
        function resetError() {
          if (errorNode) {
            errorNode.textContent = "";
          }
        }

        async function handleSubmit(event) {
          event.preventDefault();
          resetError();
          submitButton.disabled = true;
          submitButton.textContent = "验证中...";
          try {
            var result = await login(input.value);
            setToken(result.token || "");
            input.value = "";
            toggleOverlay(false);
            form.removeEventListener("submit", handleSubmit);
            resolve();
          } catch (error) {
            if (errorNode) {
              errorNode.textContent = error.message;
            }
          } finally {
            submitButton.disabled = false;
            submitButton.textContent = "进入页面";
          }
        }

        form.addEventListener("submit", handleSubmit);
        input.focus();
      });
    })();

    try {
      await unlockPromise;
    } finally {
      unlockPromise = null;
    }
  }

  async function download(url) {
    var response = await fetch(url, { headers: mergeHeaders() });
    if (response.status === 401) {
      setToken("");
      await ensureUnlocked(true);
      return download(url);
    }
    if (!response.ok) {
      var payload = await response.json().catch(function() { return {}; });
      throw new Error(payload.error || "下载失败");
    }

    var blob = await response.blob();
    var objectUrl = window.URL.createObjectURL(blob);
    var link = document.createElement("a");
    var disposition = response.headers.get("Content-Disposition") || "";
    var match = disposition.match(/filename=\"?([^\";]+)\"?/i);
    link.href = objectUrl;
    link.download = match ? match[1] : "download";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(objectUrl);
  }

  window.EasyDatasetAuth = {
    fetchJson: fetchJson,
    ensureUnlocked: ensureUnlocked,
    download: download,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", prepareOverlay);
  } else {
    prepareOverlay();
  }
})();
