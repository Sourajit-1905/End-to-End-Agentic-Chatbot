(() => {
    "use strict";

    const state = {
        threads: [],
        activeThreadId: null,
        isStreaming: false,
        pendingFiles: [],
        renameTargetId: null,
        deleteTargetId: null,
    };

    // DOM references
    const appShell = document.getElementById("appShell");
    const sidebar = document.getElementById("sidebar");
    const sidebarBackdrop = document.getElementById("sidebarBackdrop");
    const brandHome = document.getElementById("brandHome");
    const collapseSidebarBtn = document.getElementById("collapseSidebarBtn");
    const expandSearchBtn = document.getElementById("expandSearchBtn");
    const expandChatsBtn = document.getElementById("expandChatsBtn");
    const openSidebarBtn = document.getElementById("openSidebarBtn");
    const closeSidebarBtn = document.getElementById("closeSidebarBtn");
    const newChatBtn = document.getElementById("newChatBtn");
    const searchInput = document.getElementById("searchInput");
    const threadList = document.getElementById("threadList");
    const activeTitle = document.getElementById("activeTitle");
    const renameTopBtn = document.getElementById("renameTopBtn");
    const chatScroll = document.getElementById("chatScroll");
    const welcomeScreen = document.getElementById("welcomeScreen");
    const messagesEl = document.getElementById("messages");
    const composerForm = document.getElementById("composerForm");
    const promptInput = document.getElementById("promptInput");
    const sendBtn = document.getElementById("sendBtn");
    const attachBtn = document.getElementById("attachBtn");
    const fileInput = document.getElementById("fileInput");
    const attachmentStrip = document.getElementById("attachmentStrip");

    const renameModal = document.getElementById("renameModal");
    const renameInput = document.getElementById("renameInput");
    const renameCancelBtn = document.getElementById("renameCancelBtn");
    const renameSaveBtn = document.getElementById("renameSaveBtn");

    const deleteModal = document.getElementById("deleteModal");
    const deleteModalText = document.getElementById("deleteModalText");
    const deleteCancelBtn = document.getElementById("deleteCancelBtn");
    const deleteConfirmBtn = document.getElementById("deleteConfirmBtn");
    const userAvatar = document.getElementById("userAvatar");
    const userName = document.getElementById("userName");
    const userEmail = document.getElementById("userEmail");
    const logoutBtn = document.getElementById("logoutBtn");

    function clearThreadUrlParam() {
        const url = new URL(window.location.href);
        if (url.searchParams.has("thread_id")) {
            url.searchParams.delete("thread_id");
            window.history.replaceState({}, "", url.pathname + url.search);
        }
    }

    function resetChatWorkspace() {
        state.threads = [];
        state.activeThreadId = null;
        state.pendingFiles = [];
        state.renameTargetId = null;
        state.deleteTargetId = null;
        if (threadList) threadList.innerHTML = "";
        if (messagesEl) messagesEl.innerHTML = "";
        if (welcomeScreen) welcomeScreen.hidden = false;
        if (activeTitle) activeTitle.textContent = "New conversation";
        if (renameTopBtn) renameTopBtn.disabled = true;
        if (searchInput) searchInput.value = "";
        renderAttachments();
        clearThreadUrlParam();
    }

    function showEmptyState() {
        state.activeThreadId = null;
        messagesEl.innerHTML = "";
        welcomeScreen.hidden = false;
        activeTitle.textContent = "New conversation";
        if (renameTopBtn) renameTopBtn.disabled = true;
        clearThreadUrlParam();
        renderThreads();
    }

    async function authFetch(url, options = {}) {
        const res = await fetch(url, {
            ...options,
            credentials: "same-origin",
            cache: "no-store",
        });
        if (res.status === 401) {
            resetChatWorkspace();
            window.location.replace("/login?expired=1");
            throw new Error("Session expired.");
        }
        return res;
    }

    function renderUser(user) {
        if (!user) return;
        const displayName = user.name || "Account";
        const initials = displayName
            .trim()
            .split(/\s+/)
            .map((part) => part[0] || "")
            .join("")
            .slice(0, 2)
            .toUpperCase() || "U";
        if (userAvatar) {
            userAvatar.textContent = initials;
            userAvatar.setAttribute("data-tooltip", displayName);
        }
        if (userName) userName.textContent = displayName;
        if (userEmail) userEmail.textContent = user.email || "";
    }

    async function loadCurrentUser() {
        const res = await authFetch("/api/auth/me");
        const data = await res.json();
        renderUser(data.user);
        return data.user;
    }

    async function handleLogout() {
        try {
            await fetch("/api/auth/logout", {
                method: "POST",
                credentials: "same-origin",
                cache: "no-store",
            });
        } finally {
            resetChatWorkspace();
            window.location.replace("/login");
        }
    }

    const SVG_LOGO =
        '<svg class="logo-svg" viewBox="0 0 32 32" width="21" height="21" aria-hidden="true">' +
        '<use href="#agentic-logo"/>' +
        "</svg>";

    const SVG_COPY =
        '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' +
        '<rect x="9" y="9" width="13" height="13" rx="2"/>' +
        '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>' +
        "</svg>";

    const SVG_CHECK =
        '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M20 6L9 17l-5-5"/>' +
        "</svg>";

    const SVG_EDIT =
        '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M12 20h9"/>' +
        '<path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4 12.5-12.5z"/>' +
        "</svg>";

    const SVG_TRASH =
        '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6"/>' +
        "</svg>";

    const SVG_CLOSE =
        '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">' +
        '<path d="M18 6L6 18M6 6l12 12"/>' +
        "</svg>";

    const SVG_SHIELD =
        '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>' +
        '<path d="M12 8v4"/>' +
        '<path d="M12 16h.01"/>' +
        "</svg>";

    function setSidebarCollapsed(collapsed) {
        appShell.classList.toggle("sidebar-collapsed", collapsed);
        collapseSidebarBtn.setAttribute("aria-expanded", String(!collapsed));
        collapseSidebarBtn.title = collapsed ? "Expand sidebar" : "Collapse sidebar";
        try {
            localStorage.setItem("sidebar_collapsed", collapsed ? "1" : "0");
        } catch (_) {
            /* ignore storage restrictions */
        }
    }

    function restoreSidebarState() {
        try {
            if (localStorage.getItem("sidebar_collapsed") === "1") {
                setSidebarCollapsed(true);
            }
        } catch (_) {
            /* ignore */
        }
    }

    function escapeHtml(text) {
        return String(text)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function sanitizeUrl(url) {
        try {
            const parsed = new URL(url, window.location.origin);
            if (parsed.protocol === "http:" || parsed.protocol === "https:") {
                return parsed.href;
            }
        } catch (_) {
            return "#";
        }
        return "#";
    }

    function renderMarkdown(raw) {
        if (!raw) return "";
        const codeBlocks = [];

        let text = String(raw).replace(/```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```/g, (_, lang, code) => {
            const idx = codeBlocks.length;
            const safeLang = escapeHtml(lang || "code");
            const safeCode = escapeHtml(code.replace(/\n$/, ""));
            codeBlocks.push(
                `<div class="code-block">` +
                `<div class="code-header">` +
                `<span class="code-lang">${safeLang}</span>` +
                `<button type="button" class="copy-code-btn" data-copy-code="${idx}">${SVG_COPY}<span>Copy</span></button>` +
                `</div>` +
                `<pre><code data-raw-idx="${idx}">${safeCode}</code></pre>` +
                `</div>`
            );
            return `@@CODEBLOCK_${idx}@@`;
        });

        text = escapeHtml(text);
        text = text.replace(/`([^`\n]+)`/g, "<code>$1</code>");
        text = text.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, label, url) => {
            return `<a href="${escapeHtml(sanitizeUrl(url))}" target="_blank" rel="noopener noreferrer">${label}</a>`;
        });
        text = text.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
        text = text.replace(/\*([^*\n]+)\*/g, "<em>$1</em>");

        const lines = text.split("\n");
        const out = [];
        let inUl = false;
        let inOl = false;

        const closeLists = () => {
            if (inUl) { out.push("</ul>"); inUl = false; }
            if (inOl) { out.push("</ol>"); inOl = false; }
        };

        for (const line of lines) {
            const trimmed = line.trim();
            if (/^@@CODEBLOCK_\d+@@$/.test(trimmed)) {
                closeLists();
                out.push(trimmed);
            } else if (/^###\s+/.test(trimmed)) {
                closeLists();
                out.push(`<h3>${trimmed.replace(/^###\s+/, "")}</h3>`);
            } else if (/^##\s+/.test(trimmed)) {
                closeLists();
                out.push(`<h2>${trimmed.replace(/^##\s+/, "")}</h2>`);
            } else if (/^#\s+/.test(trimmed)) {
                closeLists();
                out.push(`<h1>${trimmed.replace(/^#\s+/, "")}</h1>`);
            } else if (/^[-*]\s+/.test(trimmed)) {
                if (inOl) { out.push("</ol>"); inOl = false; }
                if (!inUl) { out.push("<ul>"); inUl = true; }
                out.push(`<li>${trimmed.replace(/^[-*]\s+/, "")}</li>`);
            } else if (/^\d+\.\s+/.test(trimmed)) {
                if (inUl) { out.push("</ul>"); inUl = false; }
                if (!inOl) { out.push("<ol>"); inOl = true; }
                out.push(`<li>${trimmed.replace(/^\d+\.\s+/, "")}</li>`);
            } else if (trimmed === "") {
                closeLists();
            } else {
                closeLists();
                out.push(`<p>${trimmed}</p>`);
            }
        }
        closeLists();

        let html = out.join("\n");
        html = html.replace(/@@CODEBLOCK_(\d+)@@/g, (_, idx) => codeBlocks[Number(idx)] || "");
        return html;
    }

    function bindCopyHandlers(container) {
        container.querySelectorAll(".copy-code-btn").forEach((btn) => {
            if (btn.dataset.bound) return;
            btn.dataset.bound = "1";
            btn.addEventListener("click", async () => {
                const idx = btn.dataset.copyCode;
                const codeEl = container.querySelector(`code[data-raw-idx="${idx}"]`);
                if (!codeEl) return;
                await navigator.clipboard.writeText(codeEl.textContent || "");
                btn.innerHTML = `${SVG_CHECK}<span>Copied</span>`;
                setTimeout(() => {
                    btn.innerHTML = `${SVG_COPY}<span>Copy</span>`;
                }, 1600);
            });
        });
    }

    function scrollToBottom() {
        chatScroll.scrollTop = chatScroll.scrollHeight;
    }

    function toggleSidebar(open) {
        sidebar.classList.toggle("open", open);
        sidebarBackdrop.classList.toggle("open", open);
    }

    function updateHeaderTitle() {
        const found = state.threads.find((t) => t.id === state.activeThreadId);
        activeTitle.textContent = found ? found.name : "New conversation";
        if (renameTopBtn) renameTopBtn.disabled = !found;
    }

    function renderThreads() {
        const query = searchInput.value.trim().toLowerCase();
        const filtered = state.threads.filter((t) =>
            t.name.toLowerCase().includes(query)
        );

        threadList.innerHTML = "";
        if (filtered.length === 0) {
            const empty = document.createElement("div");
            empty.className = "thread-empty";
            empty.textContent = query ? "No matching chats" : "No conversations yet";
            threadList.appendChild(empty);
            return;
        }

        for (const thread of filtered) {
            const row = document.createElement("div");
            row.className = "thread-item" + (thread.id === state.activeThreadId ? " active" : "");

            const nameEl = document.createElement("span");
            nameEl.className = "thread-name";
            nameEl.textContent = thread.name;

            const actions = document.createElement("div");
            actions.className = "thread-actions";

            const editBtn = document.createElement("button");
            editBtn.type = "button";
            editBtn.className = "thread-action-btn";
            editBtn.title = "Rename";
            editBtn.innerHTML = SVG_EDIT;
            editBtn.addEventListener("click", (e) => {
                e.stopPropagation();
                openRenameModal(thread.id, thread.name);
            });

            const delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className = "thread-action-btn delete";
            delBtn.title = "Delete";
            delBtn.innerHTML = SVG_TRASH;
            delBtn.addEventListener("click", (e) => {
                e.stopPropagation();
                openDeleteModal(thread.id, thread.name);
            });

            actions.appendChild(editBtn);
            actions.appendChild(delBtn);

            row.appendChild(nameEl);
            row.appendChild(actions);

            row.addEventListener("click", () => {
                if (state.isStreaming) return;
                loadThread(thread.id);
                toggleSidebar(false);
            });

            threadList.appendChild(row);
        }
    }

    function appendUserMessage(text, attachmentNames = []) {
        welcomeScreen.hidden = true;
        const row = document.createElement("div");
        row.className = "msg-row user";

        const bubble = document.createElement("div");
        bubble.className = "msg-bubble-user";
        bubble.textContent = text;

        if (attachmentNames.length > 0) {
            const wrap = document.createElement("div");
            wrap.className = "msg-attachments";
            for (const name of attachmentNames) {
                const chip = document.createElement("span");
                chip.className = "file-chip";
                chip.textContent = name;
                wrap.appendChild(chip);
            }
            bubble.appendChild(wrap);
        }

        row.appendChild(bubble);
        messagesEl.appendChild(row);
        scrollToBottom();
    }

    function createAssistantMessageShell() {
        welcomeScreen.hidden = true;
        const row = document.createElement("div");
        row.className = "msg-row assistant";

        const wrap = document.createElement("div");
        wrap.className = "assistant-wrap";

        const avatar = document.createElement("div");
        avatar.className = "assistant-avatar";
        avatar.innerHTML = SVG_LOGO;

        const body = document.createElement("div");
        body.className = "assistant-body";

        const warningsEl = document.createElement("div");
        const traceEl = document.createElement("details");
        traceEl.className = "tool-trace";
        traceEl.hidden = true;
        traceEl.innerHTML =
            '<summary><span class="tool-pulse running"></span><span class="trace-label">Working...</span></summary>' +
            '<div class="tool-steps"></div>';

        const card = document.createElement("div");
        card.className = "assistant-card";
        card.innerHTML = '<div class="typing-dots"><span></span><span></span><span></span></div>';

        const actions = document.createElement("div");
        actions.className = "msg-actions";
        actions.hidden = true;

        const copyBtn = document.createElement("button");
        copyBtn.type = "button";
        copyBtn.className = "msg-action-btn";
        copyBtn.innerHTML = `${SVG_COPY}<span>Copy</span>`;

        actions.appendChild(copyBtn);
        const hitlEl = document.createElement("div");

        body.appendChild(warningsEl);
        body.appendChild(traceEl);
        body.appendChild(hitlEl);
        body.appendChild(card);
        body.appendChild(actions);

        wrap.appendChild(avatar);
        wrap.appendChild(body);
        row.appendChild(wrap);
        messagesEl.appendChild(row);
        scrollToBottom();

        return { warningsEl, traceEl, hitlEl, card, actions, copyBtn };
    }

    function renderStoredAssistantMessage(content) {
        const shell = createAssistantMessageShell();
        shell.card.innerHTML = renderMarkdown(content);
        bindCopyHandlers(shell.card);
        shell.actions.hidden = false;
        shell.copyBtn.addEventListener("click", async () => {
            await navigator.clipboard.writeText(content);
            shell.copyBtn.innerHTML = `${SVG_CHECK}<span>Copied</span>`;
            setTimeout(() => {
                shell.copyBtn.innerHTML = `${SVG_COPY}<span>Copy</span>`;
            }, 1500);
        });
    }

    function renderAttachments() {
        if (!attachmentStrip) return;
        attachmentStrip.innerHTML = "";
        if (state.pendingFiles.length === 0) {
            attachmentStrip.hidden = true;
            return;
        }
        attachmentStrip.hidden = false;
        state.pendingFiles.forEach((file, index) => {
            const chip = document.createElement("span");
            chip.className = "pending-file";
            const label = document.createElement("span");
            label.textContent = file.name;
            const remove = document.createElement("button");
            remove.type = "button";
            remove.innerHTML = SVG_CLOSE;
            remove.title = "Remove file";
            remove.addEventListener("click", () => {
                state.pendingFiles.splice(index, 1);
                renderAttachments();
            });
            chip.appendChild(label);
            chip.appendChild(remove);
            attachmentStrip.appendChild(chip);
        });
    }

    async function fetchThreads(selectId = null) {
        const res = await authFetch("/api/threads");
        const data = await res.json();
        state.threads = data.threads || [];

        const urlId = new URLSearchParams(window.location.search).get("thread_id");
        if (selectId && state.threads.some((t) => t.id === selectId)) {
            state.activeThreadId = selectId;
        } else if (urlId && state.threads.some((t) => t.id === urlId)) {
            state.activeThreadId = urlId;
        } else if (state.threads.length > 0) {
            state.activeThreadId = state.threads[0].id;
            clearThreadUrlParam();
        } else {
            showEmptyState();
            return;
        }

        renderThreads();
        updateHeaderTitle();

        if (state.activeThreadId) {
            await loadThread(state.activeThreadId);
        }
    }

    async function loadThread(threadId) {
        const res = await authFetch(`/api/threads/${encodeURIComponent(threadId)}`);
        if (!res.ok) {
            clearThreadUrlParam();
            await fetchThreads();
            return;
        }
        const data = await res.json();
        state.activeThreadId = threadId;

        const url = new URL(window.location.href);
        url.searchParams.set("thread_id", threadId);
        window.history.replaceState({}, "", url.toString());

        renderThreads();
        updateHeaderTitle();

        const msgs = data.messages || [];
        messagesEl.innerHTML = "";
        if (msgs.length === 0) {
            welcomeScreen.hidden = false;
            return;
        }

        welcomeScreen.hidden = true;
        for (const msg of msgs) {
            if (msg.role === "user") {
                appendUserMessage(msg.content);
            } else {
                renderStoredAssistantMessage(msg.content);
            }
        }
        scrollToBottom();
    }

    async function createNewChat() {
        if (state.isStreaming) return;
        const res = await authFetch("/api/threads", { method: "POST" });
        if (!res.ok) return;
        const data = await res.json();
        state.threads.unshift({ id: data.id, name: data.name });
        await loadThread(data.id);
        toggleSidebar(false);
        promptInput.focus();
    }

    function openRenameModal(id, currentName) {
        state.renameTargetId = id;
        renameInput.value = currentName || "";
        renameModal.hidden = false;
        setTimeout(() => renameInput.focus(), 40);
    }

    function closeRenameModal() {
        renameModal.hidden = true;
        state.renameTargetId = null;
    }

    async function submitRename() {
        const newName = renameInput.value.trim();
        if (!newName || !state.renameTargetId) return;
        const res = await authFetch(`/api/threads/${encodeURIComponent(state.renameTargetId)}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name: newName }),
        });
        if (!res.ok) {
            closeRenameModal();
            return;
        }
        const target = state.threads.find((t) => t.id === state.renameTargetId);
        if (target) target.name = newName;
        closeRenameModal();
        renderThreads();
        updateHeaderTitle();
    }

    function openDeleteModal(id, name) {
        state.deleteTargetId = id;
        deleteModalText.textContent = `"${name}" and its saved history will be permanently removed.`;
        deleteModal.hidden = false;
    }

    function closeDeleteModal() {
        deleteModal.hidden = true;
        state.deleteTargetId = null;
    }

    async function confirmDelete() {
        if (!state.deleteTargetId) return;
        const targetId = state.deleteTargetId;
        const res = await authFetch(`/api/threads/${encodeURIComponent(targetId)}`, {
            method: "DELETE",
        });
        if (!res.ok) {
            closeDeleteModal();
            return;
        }
        const data = await res.json();
        state.threads = data.threads || [];
        closeDeleteModal();

        if (state.threads.length === 0) {
            showEmptyState();
        } else if (state.activeThreadId === targetId) {
            await loadThread(state.threads[0].id);
        } else {
            renderThreads();
            updateHeaderTitle();
        }
    }

    function renderHitlCard(threadId, actions, shell) {
        const card = document.createElement("div");
        card.className = "hitl-card";

        const itemsHtml = (Array.isArray(actions) ? actions : [])
            .map((act) => {
                const server = escapeHtml(act.mcp_server_name || act.server_name || "MCP Server");
                const tool = escapeHtml(act.mcp_tool_name || act.name || act.tool_name || "tool");
                const reason = act.reason ? ` <span class="mcp-pill transport">${escapeHtml(act.reason)}</span>` : "";
                const argsStr = escapeHtml(JSON.stringify(act.args || {}, null, 2));
                return (
                    `<div class="hitl-action-item">` +
                    `<div class="hitl-action-meta">${server} &middot; ${tool}${reason}</div>` +
                    `<pre class="hitl-action-args">${argsStr}</pre>` +
                    `</div>`
                );
            })
            .join("");

        card.innerHTML =
            `<div class="hitl-head">${SVG_SHIELD}<span>Approval required for sensitive MCP tool call</span></div>` +
            `<p class="hitl-sub">Review the tool name and arguments below before allowing execution.</p>` +
            itemsHtml +
            `<div class="hitl-buttons">` +
            `<button type="button" class="hitl-btn approve" data-decision="approve">Approve &amp; Run</button>` +
            `<button type="button" class="hitl-btn deny" data-decision="deny">Deny</button>` +
            `</div>` +
            `<div class="hitl-status-note" hidden></div>`;

        const buttons = card.querySelectorAll(".hitl-btn");
        buttons.forEach((btn) => {
            btn.addEventListener("click", () => {
                const decision = btn.dataset.decision;
                respondToHitl(threadId, decision, card, shell);
            });
        });

        shell.hitlEl.appendChild(card);
        scrollToBottom();
    }

    async function consumeAssistantStream(response, shell, streamCtx) {
        const traceLabel = shell.traceEl.querySelector(".trace-label");
        const tracePulse = shell.traceEl.querySelector(".tool-pulse");
        const traceSteps = shell.traceEl.querySelector(".tool-steps");

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });

            const parts = buffer.split("\n\n");
            buffer = parts.pop() || "";

            for (const chunk of parts) {
                if (!chunk.startsWith("data: ")) continue;
                const evt = JSON.parse(chunk.slice(6));

                if (evt.type === "meta") {
                    if (evt.thread_id && evt.thread_id !== state.activeThreadId) {
                        state.activeThreadId = evt.thread_id;
                    }
                    if (Array.isArray(evt.warnings)) {
                        for (const warn of evt.warnings) {
                            const bar = document.createElement("div");
                            bar.className = "warning-bar";
                            bar.textContent = warn;
                            shell.warningsEl.appendChild(bar);
                        }
                    }
                } else if (evt.type === "tool_start") {
                    streamCtx.usedTools = true;
                    shell.traceEl.hidden = false;
                    shell.traceEl.open = true;
                    traceLabel.textContent = `Using ${evt.label}...`;
                    const step = document.createElement("div");
                    step.className = "tool-step";
                    step.innerHTML =
                        `<strong>${escapeHtml(evt.label)}</strong>` +
                        (evt.detail ? ` — ${escapeHtml(evt.detail)}` : "");
                    traceSteps.appendChild(step);
                    scrollToBottom();
                } else if (evt.type === "tool_end") {
                    const step = document.createElement("div");
                    step.className = "tool-step";
                    step.innerHTML = `Completed <strong>${escapeHtml(evt.label)}</strong>`;

                    if (Array.isArray(evt.sources) && evt.sources.length > 0) {
                        const sourcesWrap = document.createElement("div");
                        sourcesWrap.className = "tool-sources";
                        if (evt.source_kind === "web") {
                            for (const src of evt.sources) {
                                const a = document.createElement("a");
                                a.className = "source-pill";
                                a.href = sanitizeUrl(src.url);
                                a.target = "_blank";
                                a.rel = "noopener noreferrer";
                                a.textContent = src.domain || src.title;
                                sourcesWrap.appendChild(a);
                            }
                        } else if (evt.source_kind === "rag") {
                            for (const src of evt.sources) {
                                const span = document.createElement("span");
                                span.className = "source-pill";
                                span.textContent = `${src.source} · p.${src.page}`;
                                sourcesWrap.appendChild(span);
                            }
                        }
                        step.appendChild(sourcesWrap);
                    }
                    traceSteps.appendChild(step);
                    scrollToBottom();
                } else if (evt.type === "hitl_required") {
                    streamCtx.interrupted = true;
                    if (streamCtx.usedTools) {
                        tracePulse.classList.remove("running");
                        traceLabel.textContent = "Awaiting approval";
                    }
                    if (!streamCtx.fullText.trim()) {
                        shell.card.textContent = "Paused for your approval before running a sensitive MCP tool.";
                    }
                    renderHitlCard(evt.thread_id || state.activeThreadId, evt.actions || [], shell);
                } else if (evt.type === "token") {
                    streamCtx.fullText += evt.text;
                    shell.card.innerHTML = renderMarkdown(streamCtx.fullText);
                    bindCopyHandlers(shell.card);
                    scrollToBottom();
                } else if (evt.type === "done") {
                    if (streamCtx.interrupted) {
                        return;
                    }
                    if (streamCtx.usedTools) {
                        tracePulse.classList.remove("running");
                        tracePulse.classList.add("done");
                        traceLabel.textContent = "Tools completed";
                        shell.traceEl.open = false;
                    }
                    if (!streamCtx.fullText.trim()) {
                        shell.card.textContent = "No response was generated.";
                    }
                } else if (evt.type === "error") {
                    throw new Error(evt.message || "Streaming error.");
                }
            }
        }
    }

    function finalizeAssistantActions(shell, streamCtx) {
        if (streamCtx.interrupted) return;
        shell.actions.hidden = false;
        const copyHandler = async () => {
            await navigator.clipboard.writeText(streamCtx.fullText);
            shell.copyBtn.innerHTML = `${SVG_CHECK}<span>Copied</span>`;
            setTimeout(() => {
                shell.copyBtn.innerHTML = `${SVG_COPY}<span>Copy</span>`;
            }, 1500);
        };
        shell.copyBtn.onclick = copyHandler;
    }

    async function refreshThreadSidebar() {
        const tRes = await authFetch("/api/threads");
        const tData = await tRes.json();
        state.threads = tData.threads || state.threads;
        renderThreads();
        updateHeaderTitle();
    }

    async function respondToHitl(threadId, decision, cardEl, shell) {
        if (state.isStreaming) return;
        const buttons = cardEl.querySelectorAll(".hitl-btn");
        const noteEl = cardEl.querySelector(".hitl-status-note");
        buttons.forEach((btn) => { btn.disabled = true; });
        if (noteEl) {
            noteEl.hidden = false;
            noteEl.textContent = decision === "approve" ? "Approved — executing tool..." : "Denied — notifying assistant...";
        }

        state.isStreaming = true;
        sendBtn.disabled = true;
        shell.card.innerHTML = '<div class="typing-dots"><span></span><span></span><span></span></div>';

        const streamCtx = { fullText: "", usedTools: true, interrupted: false };
        const tracePulse = shell.traceEl.querySelector(".tool-pulse");
        const traceLabel = shell.traceEl.querySelector(".trace-label");
        if (tracePulse) tracePulse.classList.add("running");

        try {
            const response = await authFetch("/api/chat/hitl/respond", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ thread_id: threadId, decision }),
            });

            if (!response.ok) {
                const err = await response.json().catch(() => ({ detail: "Approval request failed." }));
                throw new Error(err.detail || "Approval request failed.");
            }

            cardEl.classList.add(decision === "approve" ? "resolved-approve" : "resolved-deny");
            if (noteEl) {
                noteEl.textContent = decision === "approve" ? "Approved by you." : "Denied by you.";
            }

            await consumeAssistantStream(response, shell, streamCtx);
            finalizeAssistantActions(shell, streamCtx);
            await refreshThreadSidebar();
        } catch (error) {
            shell.card.textContent = `Error: ${error.message}`;
            if (tracePulse) tracePulse.classList.remove("running");
            if (traceLabel) traceLabel.textContent = "Tool execution interrupted";
            if (noteEl) noteEl.textContent = `Error: ${error.message}`;
        } finally {
            state.isStreaming = false;
            sendBtn.disabled = false;
            scrollToBottom();
        }
    }

    async function sendMessage(overrideText = null) {
        if (state.isStreaming) return;
        const text = (overrideText !== null ? overrideText : promptInput.value).trim();
        const filesToSend = [...state.pendingFiles];

        if (!text && filesToSend.length === 0) return;

        // Lazily create a private thread owned by this user on the very first message
        if (!state.activeThreadId) {
            const createRes = await authFetch("/api/threads", { method: "POST" });
            if (!createRes.ok) return;
            const created = await createRes.json();
            state.activeThreadId = created.id;
            state.threads.unshift({ id: created.id, name: created.name });
            const url = new URL(window.location.href);
            url.searchParams.set("thread_id", created.id);
            window.history.replaceState({}, "", url.toString());
            renderThreads();
            updateHeaderTitle();
        }

        const displayPrompt =
            text || "Please analyze the attached document(s) and answer using their contents.";

        appendUserMessage(
            displayPrompt,
            filesToSend.map((f) => f.name)
        );

        if (overrideText === null) promptInput.value = "";
        promptInput.style.height = "auto";
        state.pendingFiles = [];
        renderAttachments();

        state.isStreaming = true;
        sendBtn.disabled = true;

        const shell = createAssistantMessageShell();
        const tracePulse = shell.traceEl.querySelector(".tool-pulse");
        const traceLabel = shell.traceEl.querySelector(".trace-label");

        const formData = new FormData();
        formData.append("thread_id", state.activeThreadId);
        formData.append("message", text);
        for (const file of filesToSend) {
            formData.append("files", file);
        }

        const streamCtx = { fullText: "", usedTools: false, interrupted: false };

        try {
            const response = await authFetch("/api/chat/stream", {
                method: "POST",
                body: formData,
            });

            if (!response.ok) {
                const err = await response.json().catch(() => ({ detail: "Request failed." }));
                throw new Error(err.detail || "Request failed.");
            }

            await consumeAssistantStream(response, shell, streamCtx);
            finalizeAssistantActions(shell, streamCtx);
            await refreshThreadSidebar();
        } catch (error) {
            shell.card.textContent = `Error: ${error.message}`;
            if (streamCtx.usedTools) {
                tracePulse.classList.remove("running");
                traceLabel.textContent = "Tool execution interrupted";
            }
        } finally {
            state.isStreaming = false;
            sendBtn.disabled = false;
            scrollToBottom();
        }
    }

    // Event wiring
    collapseSidebarBtn.addEventListener("click", () => {
        const isCollapsed = appShell.classList.contains("sidebar-collapsed");
        setSidebarCollapsed(!isCollapsed);
    });

    brandHome.addEventListener("click", () => {
        if (appShell.classList.contains("sidebar-collapsed")) {
            setSidebarCollapsed(false);
        }
    });

    expandSearchBtn.addEventListener("click", () => {
        setSidebarCollapsed(false);
        setTimeout(() => searchInput.focus(), 220);
    });

    expandChatsBtn.addEventListener("click", () => {
        setSidebarCollapsed(false);
    });

    openSidebarBtn.addEventListener("click", () => toggleSidebar(true));
    closeSidebarBtn.addEventListener("click", () => toggleSidebar(false));
    sidebarBackdrop.addEventListener("click", () => toggleSidebar(false));
    newChatBtn.addEventListener("click", createNewChat);
    searchInput.addEventListener("input", renderThreads);

    renameTopBtn.addEventListener("click", () => {
        const active = state.threads.find((t) => t.id === state.activeThreadId);
        if (active) openRenameModal(active.id, active.name);
    });

    renameCancelBtn.addEventListener("click", closeRenameModal);
    renameSaveBtn.addEventListener("click", submitRename);
    renameInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter") submitRename();
        if (e.key === "Escape") closeRenameModal();
    });

    deleteCancelBtn.addEventListener("click", closeDeleteModal);
    deleteConfirmBtn.addEventListener("click", confirmDelete);

    attachBtn.addEventListener("click", () => fileInput.click());
    fileInput.addEventListener("change", () => {
        const chosen = Array.from(fileInput.files || []);
        state.pendingFiles.push(...chosen);
        fileInput.value = "";
        renderAttachments();
    });

    promptInput.addEventListener("input", () => {
        promptInput.style.height = "auto";
        promptInput.style.height = `${Math.min(promptInput.scrollHeight, 160)}px`;
    });

    promptInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    });

    composerForm.addEventListener("submit", (e) => {
        e.preventDefault();
        sendMessage();
    });

    document.querySelectorAll(".starter-card").forEach((card) => {
        card.addEventListener("click", () => {
            sendMessage(card.dataset.prompt || "");
        });
    });

    if (logoutBtn) logoutBtn.addEventListener("click", handleLogout);

    // Initialize
    restoreSidebarState();
    loadCurrentUser()
        .then(() => fetchThreads())
        .catch(() => { });
})();






























