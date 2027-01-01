(() => {
  "use strict";

  const EYE_OPEN =
    '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z"/>' +
    '<circle cx="12" cy="12" r="3"/>' +
    "</svg>";

  const EYE_OFF =
    '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="M17.94 17.94A10.9 10.9 0 0 1 12 19c-6.5 0-10-7-10-7a18.5 18.5 0 0 1 5.06-5.94"/>' +
    '<path d="M9.9 4.24A9.1 9.1 0 0 1 12 4c6.5 0 10 7 10 7a18.5 18.5 0 0 1-2.16 3.19"/>' +
    '<path d="M1 1l22 22"/>' +
    "</svg>";

  document.querySelectorAll(".pw-toggle").forEach((btn) => {
    btn.innerHTML = EYE_OPEN;
    btn.addEventListener("click", () => {
      const target = document.getElementById(btn.dataset.target || "");
      if (!target) return;
      const showing = target.type === "text";
      target.type = showing ? "password" : "text";
      btn.setAttribute("aria-label", showing ? "Show password" : "Hide password");
      btn.innerHTML = showing ? EYE_OPEN : EYE_OFF;
    });
  });

  function showAlert(el, message, kind = "error", extraHtml = "") {
    if (!el) return;
    el.className = `alert show ${kind}`;
    el.textContent = message;
    if (extraHtml) {
      const span = document.createElement("div");
      span.innerHTML = extraHtml;
      el.appendChild(span);
    }
  }

  function clearAlert(el) {
    if (!el) return;
    el.className = "alert";
    el.textContent = "";
  }

  function setBusy(btn, busy, idleText, busyText) {
    if (!btn) return;
    btn.disabled = busy;
    btn.textContent = busy ? busyText : idleText;
  }

  async function postJson(url, payload) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(data.detail || "Something went wrong. Please try again.");
      err.status = res.status;
      throw err;
    }
    return data;
  }

  const alertBox = document.getElementById("authAlert");
  const params = new URLSearchParams(window.location.search);

  if (params.get("verified") === "1") {
    showAlert(alertBox, "Your email is verified. You can now sign in.", "success");
  } else if (params.get("verify_error") === "1") {
    showAlert(alertBox, "That verification link is invalid or has expired. Sign in to request a new one.", "error");
  } else if (params.get("expired") === "1") {
    showAlert(alertBox, "Your session expired. Please sign in again.", "error");
  } else if (params.get("reset") === "1") {
    showAlert(alertBox, "Password updated. Sign in with your new password.", "success");
  }

  const loginForm = document.getElementById("loginForm");
  if (loginForm) {
    const btn = document.getElementById("loginSubmit");
    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAlert(alertBox);
      const email = document.getElementById("email").value.trim();
      const password = document.getElementById("password").value;
      if (!email || !password) {
        showAlert(alertBox, "Enter both your email and password.");
        return;
      }
      setBusy(btn, true, "Sign in", "Signing in...");
      try {
        await postJson("/api/auth/login", { email, password });
        window.location.href = "/";
      } catch (err) {
        if (err.status === 403) {
          showAlert(
            alertBox,
            err.message,
            "error",
            '<button type="button" class="resend-btn" id="resendVerifyBtn">Resend verification email</button>'
          );
          const resendBtn = document.getElementById("resendVerifyBtn");
          if (resendBtn) {
            resendBtn.addEventListener("click", async () => {
              resendBtn.disabled = true;
              resendBtn.textContent = "Sending...";
              try {
                const res = await postJson("/api/auth/resend-verification", { email });
                showAlert(alertBox, res.message || "Verification email sent.", "success");
              } catch (reErr) {
                showAlert(alertBox, reErr.message);
              }
            });
          }
        } else {
          showAlert(alertBox, err.message);
        }
      } finally {
        setBusy(btn, false, "Sign in", "Signing in...");
      }
    });
  }

  const signupForm = document.getElementById("signupForm");
  if (signupForm) {
    const btn = document.getElementById("signupSubmit");
    signupForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAlert(alertBox);
      const name = document.getElementById("name").value.trim();
      const email = document.getElementById("email").value.trim();
      const password = document.getElementById("password").value;
      const confirm = document.getElementById("confirmPassword").value;

      if (name.length < 2) { showAlert(alertBox, "Enter your full name (at least 2 characters)."); return; }
      if (password.length < 8 || !/[A-Za-z]/.test(password) || !/\d/.test(password)) {
        showAlert(alertBox, "Use at least 8 characters with both letters and numbers.");
        return;
      }
      if (password !== confirm) { showAlert(alertBox, "Passwords do not match."); return; }

      setBusy(btn, true, "Create account", "Creating account...");
      try {
        const res = await postJson("/api/auth/signup", { name, email, password });
        if (res.auto_logged_in) { window.location.href = "/"; return; }
        signupForm.reset();
        showAlert(alertBox, res.message || "Account created! Check your email to verify.", "success");
      } catch (err) {
        showAlert(alertBox, err.message);
      } finally {
        setBusy(btn, false, "Create account", "Creating account...");
      }
    });
  }

  const forgotForm = document.getElementById("forgotForm");
  if (forgotForm) {
    const btn = document.getElementById("forgotSubmit");
    forgotForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAlert(alertBox);
      const email = document.getElementById("email").value.trim();
      if (!email) { showAlert(alertBox, "Enter your email address."); return; }
      setBusy(btn, true, "Send reset link", "Sending...");
      try {
        const res = await postJson("/api/auth/forgot-password", { email });
        showAlert(alertBox, res.message || "If an account exists, a reset link has been sent.", "success");
        forgotForm.reset();
      } catch (err) {
        showAlert(alertBox, err.message);
      } finally {
        setBusy(btn, false, "Send reset link", "Sending...");
      }
    });
  }

  const resetForm = document.getElementById("resetForm");
  if (resetForm) {
    const btn = document.getElementById("resetSubmit");
    const token = params.get("token") || "";
    if (!token) {
      showAlert(alertBox, "Missing reset token. Request a new password reset link.");
      btn.disabled = true;
    }
    resetForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAlert(alertBox);
      const password = document.getElementById("password").value;
      const confirm = document.getElementById("confirmPassword").value;
      if (password.length < 8 || !/[A-Za-z]/.test(password) || !/\d/.test(password)) {
        showAlert(alertBox, "Use at least 8 characters with both letters and numbers.");
        return;
      }
      if (password !== confirm) { showAlert(alertBox, "Passwords do not match."); return; }
      setBusy(btn, true, "Update password", "Updating...");
      try {
        await postJson("/api/auth/reset-password", { token, password });
        window.location.href = "/login?reset=1";
      } catch (err) {
        showAlert(alertBox, err.message);
      } finally {
        setBusy(btn, false, "Update password", "Updating...");
      }
    });
  }
})();