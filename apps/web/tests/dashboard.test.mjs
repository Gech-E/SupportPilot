import assert from "node:assert/strict";
import test from "node:test";

import { dashboardView } from "../src/components/dashboard-view.js";

const dashboardState = {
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
};

test("dashboard offers quick links to separate feature pages", () => {
  const markup = dashboardView(dashboardState);

  for (const page of ["overview", "answers", "knowledge", "analytics", "settings"]) {
    assert.match(markup, new RegExp(`href="#${page}"`));
  }
  assert.match(markup, /href="#answers"/);
  assert.match(markup, /href="#knowledge"/);
  assert.match(markup, /href="#analytics"/);
  assert.match(markup, /href="#settings"/);
});

test("each workspace route renders only its selected feature screen", () => {
  for (const page of ["overview", "answers", "knowledge", "analytics", "settings"]) {
    const markup = dashboardView({ ...dashboardState, activePage: page });
    assert.match(markup, new RegExp(`<div class="workspace-page" id="${page}">`));
    const pageSpecificIds = {
      overview: [],
      answers: ["question-form"],
      knowledge: ["file-input"],
      analytics: ["analytics-panel"],
      settings: ["settings-form"],
    };
    for (const id of pageSpecificIds[page]) assert.match(markup, new RegExp(`id="${id}"`));
    if (page !== "answers") assert.doesNotMatch(markup, /id="question-form"/);
    if (page !== "knowledge") assert.doesNotMatch(markup, /id="file-input"/);
    if (page !== "analytics") assert.doesNotMatch(markup, /id="analytics-panel"/);
    if (page !== "settings") assert.doesNotMatch(markup, /id="settings-form"/);
  }
});

test("workspace settings and analytics stay scoped to the selected business", () => {
  const markup = dashboardView({ ...dashboardState, activePage: "settings" });
  assert.match(markup, /value="Northwind"/);
  assert.match(markup, /value="sage" selected/);
  assert.match(markup, /northwind\.example/);
  const analytics = dashboardView({ ...dashboardState, activePage: "analytics" });
  assert.match(analytics, /Team hand-offs/);
  assert.match(analytics, /value="30" selected/);
});
