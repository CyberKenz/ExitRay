// Unit tests for the SnapDeploy wake target derivation (pure, no network).
import { describe, test } from "node:test";
import assert from "node:assert/strict";

import { resolveWakeTarget } from "../../lib/wake-target.ts";

describe("resolveWakeTarget", () => {
  test("derives the wake URL for a production .app container", () => {
    const target = resolveWakeTarget(
      "https://exitray-03d98.containers.snapdeploy.app/",
    );
    assert.deepEqual(target, {
      origin: "https://exitray-03d98.containers.snapdeploy.app",
      wakeUrl: "https://snapdeploy.dev/api/public/wake/exitray-03d98",
    });
  });

  test("derives the wake URL for a .dev container", () => {
    const target = resolveWakeTarget(
      "https://demo-1.containers.snapdeploy.dev",
    );
    assert.equal(
      target.wakeUrl,
      "https://snapdeploy.dev/api/public/wake/demo-1",
    );
  });

  test("keeps the origin but has no wake URL for other hosts", () => {
    const target = resolveWakeTarget("https://api.example.com");
    assert.equal(target.origin, "https://api.example.com");
    assert.equal(target.wakeUrl, null);
  });

  test("rejects a nested subdomain before the platform suffix", () => {
    const target = resolveWakeTarget(
      "https://a.b.containers.snapdeploy.app",
    );
    assert.equal(target.wakeUrl, null);
  });

  test("rejects missing or malformed targets", () => {
    assert.equal(resolveWakeTarget(undefined), null);
    assert.equal(resolveWakeTarget(""), null);
    assert.equal(resolveWakeTarget("not a url"), null);
    assert.equal(resolveWakeTarget("ftp://exitray-03d98.containers.snapdeploy.app"), null);
  });
});
