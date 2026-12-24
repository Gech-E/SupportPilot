const THEME_KEY = "supportpilot-theme";

export function createThemeController(documentRef = document, storage = localStorage) {
  const preferred = window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  let theme = storage.getItem(THEME_KEY) ?? preferred;

  function apply() {
    documentRef.documentElement.dataset.theme = theme;
    documentRef.querySelector('meta[name="theme-color"]')?.setAttribute(
      "content",
      theme === "dark" ? "#171716" : "#f5f3ee",
    );
    const toggle = documentRef.querySelector("#theme-toggle");
    if (toggle) {
      toggle.setAttribute("aria-pressed", String(theme === "dark"));
      toggle.setAttribute("aria-label", `Switch to ${theme === "dark" ? "light" : "dark"} mode`);
      toggle.title = `Switch to ${theme === "dark" ? "light" : "dark"} mode`;
      const label = toggle.querySelector("[data-theme-label]");
      if (label) label.textContent = theme === "dark" ? "Dark" : "Light";
    }
  }

  return {
    get value() { return theme; },
    apply,
    toggle() {
      theme = theme === "dark" ? "light" : "dark";
      storage.setItem(THEME_KEY, theme);
      apply();
    },
  };
}
