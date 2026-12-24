import assert from "node:assert/strict";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import test from "node:test";

import { createWebServer, resolveStaticPath } from "../server.mjs";

test("static server serves app assets with safe content types", async (context) => {
  const root = await mkdtemp(join(tmpdir(), "supportpilot-web-"));
  context.after(() => rm(root, { recursive: true, force: true }));
  await writeFile(join(root, "index.html"), "<main>SupportPilot</main>");
  const server = createWebServer(root);
  context.after(() => new Promise((resolve) => server.close(resolve)));
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  assert.ok(address && typeof address !== "string");

  const response = await fetch(`http://127.0.0.1:${address.port}/`);

  assert.equal(response.status, 200);
  assert.equal(response.headers.get("content-type"), "text/html; charset=utf-8");
  assert.match(response.headers.get("content-security-policy"), /frame-ancestors 'none'/);
  assert.match(await response.text(), /SupportPilot/);
});

test("static path resolver rejects traversal and malformed encodings", () => {
  const root = resolve("SupportPilot", "apps", "web");
  assert.equal(resolveStaticPath(root, "/index.html"), resolve(root, "index.html"));
  assert.equal(resolveStaticPath(root, "/../package.json"), null);
  assert.equal(resolveStaticPath(root, "/%E0%A4%A"), null);
});
