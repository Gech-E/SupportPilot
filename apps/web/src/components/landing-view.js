import { themeButton } from "./markup.js";

export function landingView() {
  return `
    <main class="landing-shell">
      <header class="landing-nav">
        <a class="brand" href="/" aria-label="SupportPilot home">
          <span class="brand-mark" aria-hidden="true">S</span>
          <span>supportpilot</span>
        </a>
        <nav class="landing-links" aria-label="Main navigation">
          <a href="#how-it-works">How it works</a>
          <a href="#grounded-answers">Grounded answers</a>
        </nav>
        <div class="landing-nav-actions">
          ${themeButton()}
          <button class="landing-signin" type="button" data-action="show-auth" data-mode="login">Sign in</button>
          <button class="button button-primary landing-nav-cta" type="button" data-action="show-auth" data-mode="signup">Get started <span aria-hidden="true">↗</span></button>
        </div>
      </header>

      <section class="landing-hero" aria-labelledby="landing-title">
        <div class="landing-copy">
          <div class="eyebrow"><span class="status-dot"></span> Support, grounded in your knowledge</div>
          <h1 id="landing-title">Give every answer<br />a <span>source.</span></h1>
          <p>Help your team reply with confidence using the guides and policies you already trust.</p>
          <div class="landing-hero-actions">
            <button class="button button-primary landing-primary-cta" type="button" data-action="show-auth" data-mode="signup">Build your support desk <span aria-hidden="true">↗</span></button>
            <a class="landing-secondary-cta" href="#how-it-works">See how it works <span aria-hidden="true">↓</span></a>
          </div>
          <div class="landing-proof"><span class="proof-check" aria-hidden="true">✓</span> Your documents stay in your private workspace</div>
        </div>

        <div class="landing-preview-wrap" id="grounded-answers">
          <div class="landing-orbit orbit-one" aria-hidden="true"></div>
          <div class="landing-orbit orbit-two" aria-hidden="true"></div>
          <article class="product-preview" aria-label="Preview of a cited SupportPilot answer">
            <div class="preview-topbar">
              <div class="preview-brand"><span class="preview-mark" aria-hidden="true">S</span><span>Answer studio</span></div>
              <span class="preview-live"><span class="status-dot"></span> Ready</span>
            </div>
            <div class="preview-workspace"><span>WORKSPACE</span><strong>Northstar Support</strong><span class="preview-source-count">↗ &nbsp;12 sources</span></div>
            <div class="preview-thread">
              <div class="preview-question">When can a customer return an item?</div>
              <div class="preview-answer">
                <span class="preview-answer-label"><span class="answer-spark" aria-hidden="true">✳</span> Grounded answer</span>
                <p>Unused items can be returned within 30 days of delivery.</p>
                <div class="preview-citation"><span class="citation-number">01</span><span><strong>Returns policy.pdf</strong><small>Section 2 · Return window</small></span><span class="citation-check" aria-hidden="true">✓</span></div>
              </div>
              <div class="preview-composer"><span>Ask about your documents…</span><span class="preview-send" aria-hidden="true">↑</span></div>
            </div>
          </article>
          <div class="preview-note"><span class="preview-note-icon" aria-hidden="true">↗</span><span><strong>Every reply has context</strong><small>Click a source to check the details</small></span></div>
        </div>
      </section>

      <section class="workflow-section" id="how-it-works" aria-labelledby="workflow-title">
        <div class="workflow-heading">
          <div><div class="eyebrow">A clearer way to support</div><h2 id="workflow-title">Three steps. Answers you can trust.</h2></div>
          <p>Start with what your team already knows.</p>
        </div>
        <div class="workflow-steps">
          <article class="workflow-step"><span class="step-number">01</span><span class="step-icon" aria-hidden="true">↥</span><h3>Add your guides</h3><p>Upload a help article, FAQ, or policy.</p></article>
          <span class="step-connector" aria-hidden="true">→</span>
          <article class="workflow-step"><span class="step-number">02</span><span class="step-icon" aria-hidden="true">⌕</span><h3>Ask a question</h3><p>Search your workspace in plain language.</p></article>
          <span class="step-connector" aria-hidden="true">→</span>
          <article class="workflow-step"><span class="step-number">03</span><span class="step-icon" aria-hidden="true">✳</span><h3>Review or hand off</h3><p>See the source or pass unanswered questions to your team.</p></article>
        </div>
      </section>

      <section class="landing-bottom-cta" aria-label="Get started with SupportPilot">
        <div><span class="bottom-cta-mark" aria-hidden="true">✳</span><strong>Make your knowledge easier to use.</strong></div>
        <button class="button button-primary" type="button" data-action="show-auth" data-mode="signup">Create your workspace <span aria-hidden="true">↗</span></button>
      </section>
      <footer class="landing-footer"><a class="brand" href="/" aria-label="SupportPilot home"><span class="brand-mark" aria-hidden="true">S</span><span>supportpilot</span></a><span>Clear answers. Useful sources.</span><span>© SupportPilot</span></footer>
    </main>`;
}
