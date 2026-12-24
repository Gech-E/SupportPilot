import { escapeHtml, themeButton } from "./markup.js";

export function setupView({ user, error = "" }) {
  return `
    <div class="app-shell setup-shell">
      <aside class="sidebar">
        <a class="brand" href="/" aria-label="SupportPilot home">
          <span class="brand-mark" aria-hidden="true">S</span><span>supportpilot</span>
        </a>
        <div class="sidebar-rule"></div>
        <div class="side-label">YOUR WORKSPACE</div>
        <div class="empty-workspace">No workspace yet</div>
        <div class="sidebar-spacer"></div>
        <div class="sidebar-user">
          <span class="avatar">${escapeHtml((user?.email ?? "S").slice(0, 1).toUpperCase())}</span>
          <span class="user-copy"><strong>${escapeHtml(user?.email ?? "Signed in")}</strong><small>Account owner</small></span>
          <button class="bare-button" type="button" data-action="logout" aria-label="Sign out" title="Sign out">↗</button>
        </div>
      </aside>
      <main class="main-area">
        <header class="topbar">
          <div class="breadcrumbs"><span>Workspace</span><span aria-hidden="true">/</span><strong>Getting started</strong></div>
          ${themeButton()}
        </header>
        <section class="setup-card">
          <span class="setup-illustration" aria-hidden="true">✳</span>
          <div class="eyebrow">A little room to grow</div>
          <h1>Start with your workspace.</h1>
          <p class="subtle copy-width">Give your support team a home. You can add help documents and try a cited answer right after.</p>
          <form id="workspace-form" class="stack-form">
            <label for="workspace-name">Workspace name</label>
            <input id="workspace-name" name="name" type="text" maxlength="80" placeholder="Acme support" required />
            <p class="form-error" role="alert">${escapeHtml(error)}</p>
            <button class="button button-primary" type="submit">Create workspace <span aria-hidden="true">→</span></button>
          </form>
        </section>
      </main>
    </div>`;
}
