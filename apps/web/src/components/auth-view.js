import { escapeHtml, themeButton } from "./markup.js";

export function authView({ mode = "login", error = "" } = {}) {
  const signingUp = mode === "signup";
  return `
    <main class="auth-shell">
      <header class="auth-topbar">
        <a class="brand" href="/" aria-label="SupportPilot home">
          <span class="brand-mark" aria-hidden="true">S</span>
          <span>supportpilot</span>
        </a>
        ${themeButton()}
      </header>
      <section class="auth-card" aria-labelledby="auth-title">
        <div class="eyebrow"><span class="status-dot"></span> Thoughtful support, grounded in your docs</div>
        <h1 id="auth-title">${signingUp ? "Set up your workspace." : "Welcome back."}</h1>
        <p class="subtle copy-width">
          ${signingUp
            ? "Create an account to bring your knowledge and customer support together."
            : "Sign in to pick up where your support team left off."}
        </p>
        <form id="auth-form" class="stack-form" data-mode="${signingUp ? "signup" : "login"}">
          <label for="email">Work email</label>
          <input id="email" name="email" type="email" autocomplete="email" placeholder="you@company.com" required />
          <label for="password">Password</label>
          <input id="password" name="password" type="password" autocomplete="${signingUp ? "new-password" : "current-password"}" minlength="12" placeholder="At least 12 characters" required />
          <p class="form-error" id="form-error" role="alert">${escapeHtml(error)}</p>
          <button class="button button-primary button-wide" type="submit">
            ${signingUp ? "Create account" : "Sign in"}<span aria-hidden="true">↗</span>
          </button>
        </form>
        <p class="auth-switch">
          ${signingUp ? "Already have an account?" : "New to SupportPilot?"}
          <button class="text-button" type="button" data-action="switch-auth">
            ${signingUp ? "Sign in" : "Create an account"}
          </button>
        </p>
        <div class="auth-footnote"><span aria-hidden="true">◈</span> Your workspace stays private to your team.</div>
      </section>
      <footer class="auth-footer">Built for teams who care about the details.</footer>
    </main>`;
}
