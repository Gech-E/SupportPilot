import { escapeHtml, themeButton } from "./markup.js";
import { PAGE_TITLES, workspacePageView } from "./workspace-pages.js";

export function dashboardView(state) {
  const {
    user,
    workspaces,
    workspace,
    documents,
    activePage = "overview",
  } = state;
  const initial = (user?.email ?? "S").slice(0, 1).toUpperCase();
  const selectedPage = PAGE_TITLES[activePage] ? activePage : "overview";
  const links = [
    ["overview", "⌂", "Overview"],
    ["answers", "✳", "Answer studio"],
    ["knowledge", "▤", "Knowledge base"],
    ["analytics", "↗", "Analytics"],
    ["settings", "⚙", "Settings"],
  ];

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
          ${links.map(([page, icon, label]) => `
            <a class="nav-item ${selectedPage === page ? "active" : ""}" href="#${page}" ${selectedPage === page ? 'aria-current="page"' : ""}>
              <span class="nav-icon" aria-hidden="true">${icon}</span>${label}
              ${page === "knowledge" ? `<span class="nav-count">${documents.length}</span>` : ""}
            </a>`).join("")}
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
          <div class="breadcrumbs"><span>Workspace</span><span aria-hidden="true">/</span><strong>${escapeHtml(workspace.name)}</strong><span aria-hidden="true">/</span><strong>${PAGE_TITLES[selectedPage]}</strong></div>
          <div class="topbar-actions"><span class="connection-status"><span class="status-dot"></span> Connected</span>${themeButton()}</div>
        </header>
        ${workspacePageView({ ...state, activePage: selectedPage })}
      </main>
    </div>`;
}
