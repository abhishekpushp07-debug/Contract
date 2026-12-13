import assert from "node:assert/strict";
import { getEventListeners } from "node:events";
import test from "node:test";
import { ArchiveError, getDiscovery, InvalidSearch } from "../lib/discovery-read.ts";

const url = "/api/v1/tenders?q=road&sort=value";

for (const status of [200, 400]) {
  test(`a stalled ${status} body shares the header deadline and leaves the same search retryable`, async t => {
    t.mock.timers.enable({ apis: ["setTimeout"] });
    const caller = new AbortController();
    const headers = Promise.withResolvers<Response>();
    const reading = Promise.withResolvers<void>();
    const body = Promise.withResolvers<{ total: number }>();
    const requests: AbortSignal[] = [];
    t.mock.method(globalThis, "fetch", (path: string, init: RequestInit) => {
      assert.equal(path, url);
      requests.push(init.signal!);
      return requests.length === 1 ? headers.promise : Promise.resolve(Response.json({ total: 2 }));
    });

    const first = getDiscovery(url, caller.signal);
    t.mock.timers.tick(25_000);
    assert.equal(requests[0].aborted, false);
    const response = new Response(null, { status });
    // A late body may still resolve despite the transport being cancelled.
    response.json = () => { reading.resolve(); return body.promise; };
    headers.resolve(response);
    await reading.promise;
    t.mock.timers.tick(5_000);
    await assert.rejects(first, { name: "AbortError" });
    assert.equal(requests[0].aborted, true);
    assert.equal(caller.signal.aborted, false);
    assert.equal(getEventListeners(caller.signal, "abort").length, 0);

    const retry = getDiscovery(url, caller.signal);
    assert.deepEqual(await retry, { total: 2 });
    body.resolve({ total: 99 });
    t.mock.timers.tick(30_000);
    assert.equal(requests[1].aborted, false);
    assert.equal(getEventListeners(caller.signal, "abort").length, 0);
  });
}

test("a missing response times out and changing searches cancels immediately", async t => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const requests: AbortSignal[] = [];
  t.mock.method(globalThis, "fetch", (_: string, init: RequestInit) => {
    requests.push(init.signal!);
    return new Promise<Response>(() => {});
  });
  const caller = new AbortController();
  const pending = getDiscovery(url, caller.signal);
  t.mock.timers.tick(30_000);
  await assert.rejects(pending, { name: "AbortError" });
  assert.equal(requests[0].aborted, true);
  assert.equal(caller.signal.aborted, false);

  const obsolete = getDiscovery(url, caller.signal);
  caller.abort();
  await assert.rejects(obsolete, { name: "AbortError" });
  assert.equal(requests[1].aborted, true);
  await assert.rejects(getDiscovery(url, caller.signal), { name: "AbortError" });
  assert.equal(requests.length, 2);
});

test("a completed validation response retains its specific filter error", async t => {
  const caller = new AbortController();
  t.mock.method(globalThis, "fetch", async () => Response.json({ error: "Invalid date" }, { status: 400 }));
  await assert.rejects(getDiscovery(url, caller.signal),
    error => error instanceof InvalidSearch && error.message === "Invalid date");
  assert.equal(getEventListeners(caller.signal, "abort").length, 0);
});

test("non-validation errors retain the HTTP status for the caller", async t => {
  t.mock.method(globalThis, "fetch", async () => new Response(null, { status: 403 }));
  await assert.rejects(getDiscovery(url, new AbortController().signal),
    error => error instanceof ArchiveError && error.status === 403 && error.message === "403");
});
