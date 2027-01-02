(() => {
    "use strict";

    const mcpOpenBtn = document.getElementById("openMcpBtn");
    const mcpBadge = document.getElementById("mcpActiveCount");
    const mcpBackdrop = document.getElementById("mcpBackdrop");
    const mcpDrawer = document.getElementById("mcpDrawer");
    const mcpCloseBtn = document.getElementById("mcpCloseBtn");
    const mcpAlert = document.getElementById("mcpAlert");
    const mcpServerList = document.getElementById("mcpServerList");
    const mcpAddToggleBtn = document.getElementById("mcpAddToggleBtn");
    const mcpFormWrap = document.getElementById("mcpFormWrap");
    const mcpForm = document.getElementById("mcpForm");
    const mcpFormTitle = document.getElementById("mcpFormTitle");
    const mcpCancelFormBtn = document.getElementById("mcpCancelFormBtn");
    const mcpNameInput = document.getElementById("mcpNameInput");
    const mcpTransportSelect = document.getElementById("mcpTransportSelect");
    const mcpHttpFields = document.getElementById("mcpHttpFields");
    const mcpStdioFields = document.getElementById("mcpStdioFields");
    const mcpStdioNote = document.getElementById("mcpStdioNote");
    const mcpUrlInput = document.getElementById("mcpUrlInput");
    const mcpHeadersInput = document.getElementById("mcpHeadersInput");
    const mcpCommandInput = document.getElementById("mcpCommandInput");
    const mcpArgsInput = document.getElementById("mcpArgsInput");
    const mcpEnvInput = document.getElementById("mcpEnvInput");
    const mcpApprovalAllInput = document.getElementById("mcpApprovalAllInput");
    const mcpSaveBtn = document.getElementById("mcpSaveBtn");

    if (!mcpDrawer) return;

    const state = {
        servers: [],
        allowStdio: true,
        editingId: null,
        expandedIds: new Set(),
    };

    function escapeHtml(text) {
        return String(text || "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function showAlert(message, kind = "error") {
        if (!mcpAlert) return;
        if (!message) {
            mcpAlert.textContent = "";
            mcpAlert.className = "mcp-alert";
            mcpAlert.hidden = true;
            return;
        }
        mcpAlert.textContent = message;
        mcpAlert.className = `mcp-alert ${kind}`;
        mcpAlert.hidden = false;
    }

    async function apiFetch(url, options = {}) {
        const res = await fetch(url, {
            ...options,
            credentials: "same-origin",
            cache: "no-store",
            headers: {
                ...(options.body ? { "Content-Type": "application/json" } : {}),
                ...(options.headers || {}),
            },
        });
        if (res.status === 401) {
            window.location.replace("/login?expired=1");
            throw new Error("Session expired.");
        }
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(data.detail || "Request failed.");
        }
        return data;
    }

    function parseKeyValueLines(raw) {
        const out = {};
        String(raw || "")
            .split("\n")
            .map((l) => l.trim())
            .filter(Boolean)
            .forEach((line) => {
                const idx = line.includes("=") ? line.indexOf("=") : line.indexOf(":");
                if (idx > 0) {
                    const k = line.slice(0, idx).trim();
                    const v = line.slice(idx + 1).trim();
                    if (k) out[k] = v;
                }
            });
        return out;
    }

    function updateBadge() {
        if (!mcpBadge) return;
        const activeCount = state.servers.filter((s) => s.enabled && s.status === "connected").length;
        mcpBadge.textContent = activeCount > 0 ? String(activeCount) : "";
        mcpBadge.hidden = activeCount === 0;
    }

    function syncTransportFields() {
        const isStdio = mcpTransportSelect.value === "stdio";
        mcpHttpFields.hidden = isStdio;
        mcpStdioFields.hidden = !isStdio;
        if (mcpStdioNote) {
            mcpStdioNote.textContent = state.allowStdio
                ? "Local stdio runs on this machine only. Use Streamable HTTP for hosted deployments like Render."
                : "Local stdio servers are disabled in this environment. Use a remote Streamable HTTP server.";
        }
    }

    function openForm(server = null) {
        showAlert("");
        state.editingId = server ? server.id : null;
        mcpFormTitle.textContent = server ? "Edit MCP server" : "Add MCP server";
        mcpSaveBtn.textContent = server ? "Save changes" : "Add server";
        mcpNameInput.value = server ? server.name : "";
        mcpTransportSelect.value = server ? server.transport : "streamable_http";
        mcpUrlInput.value = server && server.config ? server.config.url || "" : "";
        mcpCommandInput.value = server && server.config ? server.config.command || "python" : "python";
        mcpArgsInput.value =
            server && server.config && Array.isArray(server.config.args)
                ? server.config.args.join(" ")
                : "";
        mcpHeadersInput.value = "";
        mcpEnvInput.value = "";
        mcpHeadersInput.placeholder =
            server && server.secret_keys && server.secret_keys.length
                ? `Configured keys: ${server.secret_keys.join(", ")} (leave blank to keep)`
                : "Authorization=Bearer YOUR_TOKEN";
        mcpEnvInput.placeholder =
            server && server.secret_keys && server.secret_keys.length
                ? `Configured keys: ${server.secret_keys.join(", ")} (leave blank to keep)`
                : "API_KEY=your_value";
        mcpApprovalAllInput.checked = server ? Boolean(server.require_approval_all) : false;
        syncTransportFields();
        mcpFormWrap.hidden = false;
        mcpNameInput.focus();
    }

    function closeForm() {
        state.editingId = null;
        mcpFormWrap.hidden = true;
        mcpForm.reset();
    }

    function renderServers() {
        updateBadge();
        mcpServerList.innerHTML = "";

        if (state.servers.length === 0) {
            mcpServerList.innerHTML =
                '<div class="mcp-empty">No MCP servers configured yet. Click <strong>Add server</strong> to connect a local or remote MCP server.</div>';
            return;
        }

        for (const s of state.servers) {
            const card = document.createElement("div");
            card.className = `mcp-card ${s.status}`;
            const isExpanded = state.expandedIds.has(s.id);
            const isConnected = s.status === "connected";
            const scopeBadge = s.is_global
                ? '<span class="mcp-pill global">Global</span>'
                : '<span class="mcp-pill private">Private</span>';
            const statusLabel =
                s.status === "connected"
                    ? "Connected"
                    : s.status === "error"
                        ? "Error"
                        : "Disconnected";
            const targetSummary =
                s.transport === "streamable_http"
                    ? s.config.url || ""
                    : `${s.config.command || ""} ${(s.config.args || []).join(" ")}`.trim();

            card.innerHTML = `
        <div class="mcp-card-head">
          <div class="mcp-card-title-wrap">
            <span class="mcp-status-dot ${escapeHtml(s.status)}" title="${statusLabel}"></span>
            <div>
              <div class="mcp-card-title">
                <span>${escapeHtml(s.name)}</span>
                ${scopeBadge}
                <span class="mcp-pill transport">${s.transport === "streamable_http" ? "HTTP" : "stdio"}</span>
              </div>
              <div class="mcp-card-sub">${escapeHtml(targetSummary)}</div>
            </div>
          </div>
          <label class="mcp-switch" title="${s.enabled ? "Disable server" : "Enable server"}">
            <input type="checkbox" class="mcp-enable-toggle" ${s.enabled ? "checked" : ""} ${s.is_global ? "disabled" : ""} />
            <span></span>
          </label>
        </div>

        ${s.last_error ? `<div class="mcp-card-error">${escapeHtml(s.last_error)}</div>` : ""}

        <div class="mcp-card-actions">
          <button type="button" class="mcp-btn primary mcp-connect-btn">
            ${isConnected ? "Disconnect" : "Connect"}
          </button>
          <button type="button" class="mcp-btn mcp-refresh-btn" title="Refresh tools">
            Discover (${s.tool_count || 0})
          </button>
          <button type="button" class="mcp-btn mcp-inspect-btn">
            ${isExpanded ? "Hide tools" : "Tools"}
          </button>
          ${s.is_global
                    ? ""
                    : `<button type="button" class="mcp-btn mcp-edit-btn">Edit</button>
                 <button type="button" class="mcp-btn danger mcp-delete-btn">Remove</button>`
                }
        </div>

        <div class="mcp-tools-panel" ${isExpanded ? "" : "hidden"}></div>
      `;

            // Bind actions
            const enableToggle = card.querySelector(".mcp-enable-toggle");
            if (enableToggle && !s.is_global) {
                enableToggle.addEventListener("change", async () => {
                    try {
                        showAlert("");
                        await apiFetch(`/api/mcp/servers/${encodeURIComponent(s.id)}`, {
                            method: "PATCH",
                            body: JSON.stringify({ enabled: enableToggle.checked }),
                        });
                        await loadServers();
                    } catch (err) {
                        showAlert(err.message);
                        enableToggle.checked = !enableToggle.checked;
                    }
                });
            }

            const connectBtn = card.querySelector(".mcp-connect-btn");
            connectBtn.addEventListener("click", async () => {
                connectBtn.disabled = true;
                connectBtn.textContent = isConnected ? "Disconnecting..." : "Connecting...";
                try {
                    showAlert("");
                    const endpoint = isConnected ? "disconnect" : "connect";
                    await apiFetch(`/api/mcp/servers/${encodeURIComponent(s.id)}/${endpoint}`, {
                        method: "POST",
                    });
                    if (!isConnected) state.expandedIds.add(s.id);
                    await loadServers();
                } catch (err) {
                    showAlert(err.message);
                    await loadServers();
                }
            });

            const refreshBtn = card.querySelector(".mcp-refresh-btn");
            refreshBtn.addEventListener("click", async () => {
                refreshBtn.disabled = true;
                refreshBtn.textContent = "Discovering...";
                try {
                    showAlert("");
                    await apiFetch(`/api/mcp/servers/${encodeURIComponent(s.id)}/discover`, {
                        method: "POST",
                    });
                    state.expandedIds.add(s.id);
                    await loadServers();
                } catch (err) {
                    showAlert(err.message);
                    await loadServers();
                }
            });

            const inspectBtn = card.querySelector(".mcp-inspect-btn");
            inspectBtn.addEventListener("click", () => {
                if (state.expandedIds.has(s.id)) state.expandedIds.delete(s.id);
                else state.expandedIds.add(s.id);
                renderServers();
            });

            const editBtn = card.querySelector(".mcp-edit-btn");
            if (editBtn) editBtn.addEventListener("click", () => openForm(s));

            const deleteBtn = card.querySelector(".mcp-delete-btn");
            if (deleteBtn) {
                deleteBtn.addEventListener("click", async () => {
                    if (!window.confirm(`Remove MCP server "${s.name}"?`)) return;
                    try {
                        showAlert("");
                        await apiFetch(`/api/mcp/servers/${encodeURIComponent(s.id)}`, {
                            method: "DELETE",
                        });
                        state.expandedIds.delete(s.id);
                        await loadServers();
                    } catch (err) {
                        showAlert(err.message);
                    }
                });
            }

            // Render discovered tools inspector
            const toolsPanel = card.querySelector(".mcp-tools-panel");
            if (isExpanded && toolsPanel) {
                const tools = s.tools || [];
                if (tools.length === 0) {
                    toolsPanel.innerHTML =
                        '<div class="mcp-tool-empty">No tools discovered yet. Click Connect or Discover.</div>';
                } else {
                    const disabledSet = new Set(s.disabled_tools || []);
                    const sensitiveSet = new Set(s.sensitive_tools || []);
                    for (const t of tools) {
                        const tRow = document.createElement("div");
                        tRow.className = "mcp-tool-row";
                        const isDisabled = disabledSet.has(t.name);
                        const isSens = s.require_approval_all || sensitiveSet.has(t.name);
                        const schemaStr = JSON.stringify(t.input_schema || {}, null, 2);

                        tRow.innerHTML = `
              <div class="mcp-tool-head">
                <div>
                  <code class="mcp-tool-name">${escapeHtml(t.name)}</code>
                  <p class="mcp-tool-desc">${escapeHtml(t.description || "No description provided.")}</p>
                </div>
                ${s.is_global
                                ? ""
                                : `<div class="mcp-tool-toggles">
                        <label title="Allow agent to call this tool">
                          <input type="checkbox" class="tool-enable-cb" ${!isDisabled ? "checked" : ""} />
                          <span>Enabled</span>
                        </label>
                        <label title="Require HITL confirmation before running">
                          <input type="checkbox" class="tool-hitl-cb" ${isSens ? "checked" : ""} ${s.require_approval_all ? "disabled" : ""} />
                          <span>Approval</span>
                        </label>
                      </div>`
                            }
              </div>
              <details class="mcp-schema-details">
                <summary>Input schema</summary>
                <pre><code>${escapeHtml(schemaStr)}</code></pre>
              </details>
            `;

                        const enableCb = tRow.querySelector(".tool-enable-cb");
                        if (enableCb) {
                            enableCb.addEventListener("change", async () => {
                                const next = new Set(s.disabled_tools || []);
                                if (enableCb.checked) next.delete(t.name);
                                else next.add(t.name);
                                try {
                                    await apiFetch(`/api/mcp/servers/${encodeURIComponent(s.id)}`, {
                                        method: "PATCH",
                                        body: JSON.stringify({ disabled_tools: Array.from(next) }),
                                    });
                                    await loadServers();
                                } catch (err) {
                                    showAlert(err.message);
                                }
                            });
                        }

                        const hitlCb = tRow.querySelector(".tool-hitl-cb");
                        if (hitlCb && !s.require_approval_all) {
                            hitlCb.addEventListener("change", async () => {
                                const next = new Set(s.sensitive_tools || []);
                                if (hitlCb.checked) next.add(t.name);
                                else next.delete(t.name);
                                try {
                                    await apiFetch(`/api/mcp/servers/${encodeURIComponent(s.id)}`, {
                                        method: "PATCH",
                                        body: JSON.stringify({ sensitive_tools: Array.from(next) }),
                                    });
                                    await loadServers();
                                } catch (err) {
                                    showAlert(err.message);
                                }
                            });
                        }

                        toolsPanel.appendChild(tRow);
                    }
                }
            }

            mcpServerList.appendChild(card);
        }
    }

    async function loadServers() {
        try {
            const data = await apiFetch("/api/mcp/servers");
            state.servers = data.servers || [];
            state.allowStdio = data.allow_stdio !== false;
            syncTransportFields();
            renderServers();
        } catch (err) {
            showAlert(err.message);
        }
    }

    function openDrawer() {
        mcpDrawer.hidden = false;
        mcpBackdrop.hidden = false;
        requestAnimationFrame(() => {
            mcpDrawer.classList.add("open");
            mcpBackdrop.classList.add("open");
        });
        loadServers();
    }

    function closeDrawer() {
        mcpDrawer.classList.remove("open");
        mcpBackdrop.classList.remove("open");
        setTimeout(() => {
            mcpDrawer.hidden = true;
            mcpBackdrop.hidden = true;
        }, 240);
    }

    mcpForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        showAlert("");
        const transport = mcpTransportSelect.value;
        const name = mcpNameInput.value.trim();
        const config =
            transport === "streamable_http"
                ? { url: mcpUrlInput.value.trim() }
                : {
                    command: mcpCommandInput.value.trim(),
                    args: mcpArgsInput.value
                        .trim()
                        .split(/\s+/)
                        .filter(Boolean),
                };
        const rawSecrets =
            transport === "streamable_http"
                ? mcpHeadersInput.value
                : mcpEnvInput.value;
        const parsedSecrets = parseKeyValueLines(rawSecrets);
        const hasNewSecrets = Object.keys(parsedSecrets).length > 0;

        mcpSaveBtn.disabled = true;
        try {
            if (state.editingId) {
                await apiFetch(`/api/mcp/servers/${encodeURIComponent(state.editingId)}`, {
                    method: "PATCH",
                    body: JSON.stringify({
                        name,
                        transport,
                        config,
                        require_approval_all: mcpApprovalAllInput.checked,
                        ...(hasNewSecrets ? { secrets: parsedSecrets, replace_secrets: true } : {}),
                    }),
                });
            } else {
                await apiFetch("/api/mcp/servers", {
                    method: "POST",
                    body: JSON.stringify({
                        name,
                        transport,
                        config,
                        secrets: parsedSecrets,
                        require_approval_all: mcpApprovalAllInput.checked,
                        enabled: true,
                    }),
                });
            }
            closeForm();
            await loadServers();
        } catch (err) {
            showAlert(err.message);
        } finally {
            mcpSaveBtn.disabled = false;
        }
    });

    if (mcpOpenBtn) mcpOpenBtn.addEventListener("click", openDrawer);
    if (mcpCloseBtn) mcpCloseBtn.addEventListener("click", closeDrawer);
    if (mcpBackdrop) mcpBackdrop.addEventListener("click", closeDrawer);
    if (mcpAddToggleBtn) mcpAddToggleBtn.addEventListener("click", () => openForm(null));
    if (mcpCancelFormBtn) mcpCancelFormBtn.addEventListener("click", closeForm);
    if (mcpTransportSelect) mcpTransportSelect.addEventListener("change", syncTransportFields);

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && !mcpDrawer.hidden) closeDrawer();
    });

    // Load initial active count silently on startup
    loadServers();
})();



