import assert from "node:assert/strict";
import test from "node:test";

import { dashboardView } from "../src/components/dashboard-view.js";

test("dashboard offers quick links and business specific settings and analytics", () => {
  const markup = dashboardView({
    user: { email: "owner@example.com" },
    workspaces: [{ id: "workspace-id", name: "Northwind", role: "owner" }],
    workspace: {
      id: "workspace-id",
      name: "Northwind",
      allowed_origins: ["https://northwind.example"],
      confidence_threshold: 0.65,
      brand_color: "sage",
    },
    documents: [],
    messages: [],
    answerCount: 0,
    handoffCount: 0,
    analytics: {
      total_questions: 2,
      answered: 1,
      handoffs: 1,
      answer_rate: 0.5,
      daily: [{ date: "2026-12-24", answered: 1, handoffs: 1 }],
    },
    analyticsDays: 30,
  });

  for (const id of ["overview", "answer-panel", "knowledge-panel", "analytics-panel", "settings-panel"]) {
    assert.match(markup, new RegExp(`href="#${id}"`));
    assert.match(markup, new RegExp(`id="${id}"`));
  }
  assert.match(markup, /value="Northwind"/);
  assert.match(markup, /value="sage" selected/);
  assert.match(markup, /northwind\.example/);
  assert.match(markup, /Questions/);
  assert.match(markup, /Team hand-offs/);
});
