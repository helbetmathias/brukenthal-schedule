import test from "node:test";
import assert from "node:assert/strict";
import worker from "./worker.mjs";

test("dispatches at local hours across seasons, weekends and DST", async t => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, opts) => {
    assert.equal(url, "https://api.github.com/repos/helbetmathias/brukenthal-schedule/actions/workflows/update.yml/dispatches");
    assert.equal(opts.method, "POST");
    assert.equal(opts.redirect, "manual");
    assert.deepEqual(JSON.parse(opts.body), { ref: "main", inputs: { force: false } });
    calls.push(url);
    return new Response(null, {status: 204});
  });
  t.mock.method(console, "log", () => {});
  for (const [start, hours, step] of [
    ["2026-12-13T22:23Z", 24, 3], ["2026-07-12T21:23Z", 24, 3],
    ["2026-03-28T22:23Z", 23, 1], ["2026-10-24T21:23Z", 25, 1]
  ]) {
    for (let h = 0; h < hours; h++) {
      const before = calls.length;
      await worker.scheduled({scheduledTime: Date.parse(start) + h * 3600000}, {GITHUB_TOKEN:"dummy"});
      assert.equal(calls.length - before, Number(h % step === 0));
    }
  }
});

test("fails visibly on missing credentials and GitHub rejection", async t => {
  const event = {scheduledTime: Date.parse("2026-12-13T22:23Z")};
  t.mock.method(globalThis, "fetch", async () => new Response(null, {status: 403}));
  await assert.rejects(worker.scheduled(event, {}), /Missing/);
  await assert.rejects(worker.scheduled(event, {GITHUB_TOKEN:"dummy"}), /HTTP 403/);
});

test("rejects redirects instead of forwarding authorization", async t => {
  const request = t.mock.method(globalThis, "fetch", async () => new Response(null, {status: 307}));
  await assert.rejects(worker.scheduled({scheduledTime: Date.parse("2026-12-16T10:23Z")}, {GITHUB_TOKEN:"dummy"}), /HTTP 307/);
  assert.equal(request.mock.callCount(), 1);
});
