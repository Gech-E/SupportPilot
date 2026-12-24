import assert from "node:assert/strict";
import test from "node:test";

import { ApiError, createApiClient } from "../src/api.js";

test("answer requests include cookies and the CSRF header", async () => {
  let captured;
  const client = createApiClient({
    baseUrl: "http://127.0.0.1:8000/api/v1/",
    getCsrfToken: () => "csrf-test-token",
    fetchImpl: async (url, options) => {
      captured = { url, options };
      return Response.json({ status: "insufficient_evidence", citations: [] });
    },
  });

  await client.answer("workspace-id", "How do I reset my password?");

  assert.equal(captured.url, "http://127.0.0.1:8000/api/v1/workspaces/workspace-id/answers");
  assert.equal(captured.options.credentials, "include");
  assert.equal(captured.options.headers["X-CSRF-Token"], "csrf-test-token");
  assert.deepEqual(JSON.parse(captured.options.body), { question: "How do I reset my password?" });
});

test("document uploads leave multipart content type to the browser", async () => {
  let capturedHeaders;
  const client = createApiClient({
    getCsrfToken: () => "csrf-test-token",
    fetchImpl: async (_url, options) => {
      capturedHeaders = options.headers;
      return Response.json({ id: "document-id", status: "pending" }, { status: 202 });
    },
  });

  await client.uploadDocument("workspace-id", new File(["Support hours are 9 to 5."], "guide.txt"));

  assert.equal(capturedHeaders["X-CSRF-Token"], "csrf-test-token");
  assert.equal("Content-Type" in capturedHeaders, false);
});

test("workspace settings and analytics use workspace scoped routes", async () => {
  const requests = [];
  const client = createApiClient({
    getCsrfToken: () => "csrf-test-token",
    fetchImpl: async (url, options) => {
      requests.push({ url, options });
      return Response.json({ id: "workspace-id" });
    },
  });

  await client.updateWorkspace("workspace-id", { brand_color: "sage" });
  await client.workspaceAnalytics("workspace-id", 7);

  assert.equal(requests[0].url, "http://127.0.0.1:8000/api/v1/workspaces/workspace-id");
  assert.equal(requests[0].options.method, "PATCH");
  assert.equal(requests[0].options.headers["X-CSRF-Token"], "csrf-test-token");
  assert.equal(requests[1].url, "http://127.0.0.1:8000/api/v1/workspaces/workspace-id/analytics?days=7");
});

test("API errors preserve the safe server message and code", async () => {
  const client = createApiClient({
    fetchImpl: async () => Response.json({
      error: { code: "not_found", message: "Workspace not found." },
    }, { status: 404 }),
  });

  await assert.rejects(client.me(), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.status, 404);
    assert.equal(error.code, "not_found");
    assert.equal(error.message, "Workspace not found.");
    return true;
  });
});

test("state-changing calls fail before fetch when the CSRF cookie is missing", async () => {
  let called = false;
  const client = createApiClient({
    getCsrfToken: () => "",
    fetchImpl: async () => {
      called = true;
      return Response.json({});
    },
  });

  await assert.rejects(client.createWorkspace({ name: "Acme" }), { code: "csrf_failed" });
  assert.equal(called, false);
});
