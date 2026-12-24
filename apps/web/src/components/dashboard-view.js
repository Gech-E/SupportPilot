import { escapeHtml, themeButton } from "./markup.js";

function statusLabel(status) {
  return {
    indexed: "Ready",
    pending: "Processing",
    processing: "Processing",
    failed: "Needs attention",
  }[status] ?? status;
}

function documentRows(documents) {
  if (!documents.length) {
    return `<div class="empty-documents"><span class="empty-doc-icon" aria-hidden="true">▤</span>
      <strong>Your knowledge base is ready for its first file.</strong>
      <span>Upload a guide, policy, or FAQ to give your answers useful context.</span></div>`;
  }
  return documents.map((document) => `
    <article class="document-row">
      <span class="file-icon" aria-hidden="true">${document.content_type === "application/pdf" ? "PDF" : "TXT"}</span>
      <span class="document-copy"><strong>${escapeHtml(document.filename)}</strong><small>${Math.max(1, Math.ceil(document.size_bytes / 1024))} KB</small></span>
      <span class="doc-status doc-status-${escapeHtml(document.status)}"><span class="status-dot"></span>${escapeHtml(statusLabel(document.status))}</span>
    </article>`).join("");
}

function chatItem(message) {
  if (message.kind === "question") {
    return `<div class="chat-line user-line"><div class="user-bubble">${escapeHtml(message.text)}</div><span class="chat-avatar user-avatar">You</span></div>`;
  }
  if (message.error) {
    return `<div class="chat-line assistant-line"><span class="chat-avatar ai-avatar">✳</span><div class="assistant-bubble handoff-bubble" role="alert">${escapeHtml(message.error)}</div></div>`;
  }
  if (message.loading) {
    return `<div class="chat-line assistant-line"><span class="chat-avatar ai-avatar">✳</span><div class="assistant-bubble loading-bubble"><span class="loader"></span> Looking through your knowledge base…</div></div>`;
  }
  const answer = message.result;
  const isAnswered = answer.status === "answered";
  const citations = answer.citations.map((citation, index) => `
    <details class="citation-card">
      <summary><span class="citation-number">${String(index + 1).padStart(2, "0")}</span>
        <span><strong>${escapeHtml(citation.filename)}</strong><small>Source · section ${citation.chunk_index + 1}</small></span>
        <span class="citation-chevron" aria-hidden="true">⌄</span>
      </summary>
      <p>${escapeHtml(citation.excerpt)}</p>
    </details>`).join("");
  return `<div class="chat-line assistant-line"><span class="chat-avatar ai-avatar">✳</span>
    <div class="assistant-content">
      <div class="assistant-bubble ${isAnswered ? "" : "handoff-bubble"}">
        ${isAnswered ? escapeHtml(answer.answer) : "I couldn’t find enough support in your documents to answer confidently."}
      </div>
      ${isAnswered ? `<div class="citation-list"><div class="citation-heading"><span>Sources</span><span>${answer.citations.length} cited</span></div>${citations}</div>` : `<div class="handoff-note"><span aria-hidden="true">↗</span> Ready to hand this question to your team.</div>`}
    </div></div>`;
}

function starterPrompts() {
  const examples = [
    "How do I reset my password?",
    "What are your support hours?",
    "How long do refunds take?",
  ];
  return `<div class="chat-empty"><span class="chat-empty-mark" aria-hidden="true">✳</span>
    <strong>Ask your knowledge base.</strong>
    <p>Answers are grounded in your documents and show where they came from.</p>
    <div class="prompt-pills">${examples.map((example) => `<button type="button" class="prompt-pill" data-prompt="${escapeHtml(example)}">${escapeHtml(example)} <span aria-hidden="true">↗</span></button>`).join("")}</div>
  </div>`;
}

export function dashboardView({
  user,
  workspaces,
  workspace,
  documents,
  messages,
  answerCount,
  handoffCount,
  answerPending = false,
  notice = "",
}) {
  const name = user?.email?.split("@")[0] ?? "there";
  const firstName = name.split(/[._-]/)[0];
  const initial = (user?.email ?? "S").slice(0, 1).toUpperCase();
  return `
    <div class="app-shell">
      <aside class="sidebar">
        <a class="brand" href="/" aria-label="SupportPilot home">
          <span class="brand-mark" aria-hidden="true">S</span><span>supportpilot</span>
        </a>
        <div class="sidebar-rule"></div>
        <label class="side-label" for="workspace-select">WORKSPACE</label>
        <select id="workspace-select" class="workspace-select" aria-label="Select workspace">
          ${workspaces.map((item) => `<option value="${escapeHtml(item.id)}" ${item.id === workspace.id ? "selected" : ""}>${escapeHtml(item.name)}</option>`).join("")}
        </select>
        <div class="side-label nav-label">YOUR SPACE</div>
        <nav class="side-nav" aria-label="Workspace sections">
          <a class="nav-item active" href="#answer-panel"><span class="nav-icon" aria-hidden="true">✳</span> Answer studio</a>
          <a class="nav-item" href="#knowledge-panel"><span class="nav-icon" aria-hidden="true">▤</span> Knowledge base <span class="nav-count">${documents.length}</span></a>
        </nav>
        <div class="sidebar-hint"><span class="hint-sparkle" aria-hidden="true">✦</span><strong>Ground every answer.</strong><p>Add your own documents and see each response cite its source.</p></div>
        <div class="sidebar-spacer"></div>
        <div class="sidebar-user">
          <span class="avatar">${escapeHtml(initial)}</span>
          <span class="user-copy"><strong>${escapeHtml(user?.email ?? "Signed in")}</strong><small>Workspace member</small></span>
          <button class="bare-button" type="button" data-action="logout" aria-label="Sign out" title="Sign out">↗</button>
        </div>
      </aside>
      <main class="main-area">
        <header class="topbar">
          <div class="breadcrumbs"><span>Workspace</span><span aria-hidden="true">/</span><strong>${escapeHtml(workspace.name)}</strong></div>
          <div class="topbar-actions"><span class="connection-status"><span class="status-dot"></span> Connected</span>${themeButton()}</div>
        </header>
        <section class="page-intro">
          <div><div class="eyebrow">YOUR SUPPORT DESK</div><h1>Good to see you, ${escapeHtml(firstName)}.</h1><p class="subtle">A clear view of your knowledge and the answers it can support.</p></div>
          <div class="intro-date"><span class="live-indicator"></span> Workspace ready</div>
        </section>
        ${notice ? `<div class="notice-bar" role="status"><span aria-hidden="true">✦</span>${escapeHtml(notice)}</div>` : ""}
        <section class="stat-grid" aria-label="Workspace overview">
          <article class="stat-card"><span>Knowledge files</span><strong>${documents.length}</strong><small><span class="stat-mark">↗</span> ${documents.filter((item) => item.status === "indexed").length} indexed and ready</small></article>
          <article class="stat-card"><span>Questions this session</span><strong>${answerCount}</strong><small><span class="stat-mark">✳</span> Asked in this workspace</small></article>
          <article class="stat-card"><span>Hand-off signals</span><strong>${handoffCount}</strong><small><span class="stat-mark handoff-mark">↗</span> Need a teammate’s help</small></article>
        </section>
        <div class="workspace-grid">
          <section class="panel knowledge-panel" id="knowledge-panel" aria-labelledby="knowledge-title">
            <header class="panel-header">
              <div><div class="eyebrow">YOUR SOURCES</div><h2 id="knowledge-title">Knowledge base</h2></div>
              <span class="panel-kicker">${documents.length} ${documents.length === 1 ? "file" : "files"}</span>
            </header>
            <label class="upload-zone" for="file-input" tabindex="0">
              <span class="upload-icon" aria-hidden="true">↑</span>
              <span><strong>Add a document</strong><small>PDF, TXT, or Markdown · up to 10 MB</small></span>
              <span class="button button-small">Browse files</span>
            </label>
            <input id="file-input" class="visually-hidden" type="file" accept=".pdf,.txt,.md,.markdown,application/pdf,text/plain,text/markdown" />
            <div class="document-list" aria-live="polite">${documentRows(documents)}</div>
            <footer class="panel-foot"><span class="privacy-icon" aria-hidden="true">◈</span> Only members of this workspace can access these files.</footer>
          </section>
          <section class="panel chat-panel" id="answer-panel" aria-labelledby="answer-title">
            <header class="panel-header chat-panel-header">
              <div><div class="eyebrow">DOCUMENT-GROUNDED</div><h2 id="answer-title">Answer studio</h2></div>
              <span class="model-badge"><span class="status-dot"></span> Citations on</span>
            </header>
            <div class="chat-thread" id="chat-thread" aria-live="polite" aria-relevant="additions text">
              ${messages.length ? messages.map(chatItem).join("") : starterPrompts()}
            </div>
            <form id="question-form" class="composer">
              <label class="visually-hidden" for="question-input">Ask a question about your documents</label>
              <textarea id="question-input" name="question" rows="1" maxlength="2000" placeholder="Ask something about your business…" ${answerPending ? "disabled" : ""} required></textarea>
              <div class="composer-footer"><span class="composer-hint"><span aria-hidden="true">↳</span> Answers use only indexed workspace documents</span>
                <button class="send-button" type="submit" aria-label="Send question" ${answerPending ? "disabled" : ""}>↑</button>
              </div>
            </form>
          </section>
        </div>
        <footer class="page-footer"><span>SupportPilot</span><span>Built around your knowledge.</span></footer>
      </main>
    </div>`;
}
