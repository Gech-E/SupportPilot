export function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
}

export function themeButton() {
  return `
    <button class="icon-button theme-button" id="theme-toggle" type="button" aria-pressed="false">
      <span aria-hidden="true">◐</span>
      <span data-theme-label>Light</span>
    </button>`;
}
