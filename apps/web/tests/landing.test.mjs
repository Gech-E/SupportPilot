import assert from "node:assert/strict";
import test from "node:test";

import { landingView } from "../src/components/landing-view.js";

test("landing page presents a short hero, clear workflow, and signup actions", () => {
  const markup = landingView();

  assert.match(markup, /<h1 id="landing-title">Give every answer<br \/>a <span>source\.<\/span><\/h1>/);
  assert.match(markup, /id="how-it-works"/);
  assert.equal((markup.match(/class="workflow-step"/g) ?? []).length, 3);
  assert.equal((markup.match(/data-action="show-auth" data-mode="signup"/g) ?? []).length, 3);
  assert.match(markup, /aria-label="Preview of a cited SupportPilot answer"/);
});

