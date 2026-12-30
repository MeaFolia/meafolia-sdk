import assert from "node:assert/strict";
import test from "node:test";

import {
  DEFAULT_MODULE,
  DEFAULT_VERSION,
  MeaFoliaClient,
  MeaFoliaError,
  SDK_VERSION,
  findCommonSlot,
} from "../src/index.mjs";

const WINDOWS = [
  { start_minute: 540, end_minute: 630 },
  { start_minute: 570, end_minute: 660 },
];

function buildMockTransport({ runLimit = 10, failRunsStatus = null, delayMs = 0 } = {}) {
  let runCount = 0;
  const routes = new Map([
    [
      "https://meafolia.com/.well-known/api-catalog",
      {
        status: 200,
        contentType: 'application/linkset+json; profile="https://www.rfc-editor.org/info/rfc9727"',
        body: {
          linkset: [
            {
              anchor: "https://api.meafolia.com/v1/public",
              "service-desc": [{ href: "https://api.meafolia.com/openapi.json", type: "application/json" }],
            },
          ],
        },
      },
    ],
    [
      "https://api.meafolia.com/openapi.json",
      {
        status: 200,
        contentType: "application/json",
        body: {
          servers: [{ url: "https://api.meafolia.com" }],
          paths: {
            "/v1/public/modules": { get: { operationId: "searchPublic", security: [] } },
            "/v1/public/runs": { post: { operationId: "runPublic", security: [] } },
          },
        },
      },
    ],
    [
      "https://api.meafolia.com/v1/public/modules?tag=scheduling",
      {
        status: 200,
        contentType: "application/json",
        body: {
          revision: 1,
          modules: [
            {
              module: "schedule.find_slots",
              version: "1.0.0",
              tag: "scheduling",
              publisher: "meafolia",
              operation: "runPublic",
              data_class: "minute_offsets_only",
              effect: "none",
              fee_minor: 0,
            },
          ],
        },
      },
    ],
  ]);

  // Emulate Chromium's strict Window.fetch receiver check (`Illegal invocation` if `this` is client instance).
  async function strictFetch(url, init = {}) {
    if (this !== undefined && this !== globalThis) {
      throw new TypeError("Failed to execute 'fetch' on 'Window': Illegal invocation");
    }
    if (delayMs > 0) {
      await new Promise((resolve, reject) => {
        const t = setTimeout(resolve, delayMs);
        init.signal?.addEventListener("abort", () => {
          clearTimeout(t);
          reject(new DOMException("Aborted", "AbortError"));
        });
      });
    }
    if (url === "https://api.meafolia.com/v1/public/runs" && init.method === "POST") {
      if (failRunsStatus === 503) {
        return new Response(JSON.stringify({ code: "unavailable", retryable: true }), {
          status: 503,
          headers: { "content-type": "application/json" },
        });
      }
      runCount += 1;
      if (runCount > runLimit) {
        return new Response(JSON.stringify({ code: "rate_limited", retryable: true }), {
          status: 429,
          headers: { "content-type": "application/json", "retry-after": "60" },
        });
      }
      const req = JSON.parse(String(init.body || "{}"));
      const res = findCommonSlot(req.input.windows, req.input.duration_minutes);
      return new Response(JSON.stringify(res), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    }
    const hit = routes.get(url);
    if (!hit) return new Response(JSON.stringify({ code: "not_found", retryable: false }), { status: 404 });
    return new Response(JSON.stringify(hit.body), {
      status: hit.status,
      headers: { "content-type": hit.contentType },
    });
  }

  return { routes, strictFetch };
}

test("offline findCommonSlot and strict input validation", () => {
  assert.equal(SDK_VERSION, "0.1.1");
  assert.deepEqual(findCommonSlot(WINDOWS, 30), {
    module: DEFAULT_MODULE,
    version: DEFAULT_VERSION,
    slot: { start_minute: 570, end_minute: 600 },
    reason: "found",
    fee_minor: 0,
  });
  assert.deepEqual(findCommonSlot(WINDOWS, 60).slot, { start_minute: 570, end_minute: 630 });
  assert.equal(findCommonSlot(WINDOWS, 61).reason, "no_overlap");
  assert.equal(findCommonSlot(WINDOWS, 61).slot, null);
  assert.equal(
    findCommonSlot(
      [
        { start_minute: 540, end_minute: 630 },
        { start_minute: 630, end_minute: 660 },
      ],
      1
    ).reason,
    "no_overlap"
  );
  assert.deepEqual(
    findCommonSlot(Array.from({ length: 8 }, () => ({ start_minute: 1439, end_minute: 1440 })), 1).slot,
    { start_minute: 1439, end_minute: 1440 }
  );

  assert.throws(() => new MeaFoliaClient("http://api.meafolia.com"), { code: "invalid_origin" });
  assert.throws(() => new MeaFoliaClient("https://api.meafolia.com/extra"), { code: "invalid_origin" });
  assert.throws(
    () => findCommonSlot([{ start_minute: 540, end_minute: 630, name: "pii" }, WINDOWS[1]], 30),
    { code: "invalid_request" }
  );
  assert.throws(() => findCommonSlot(WINDOWS, 241), { code: "invalid_request" });
});

test("default globalThis.fetch avoids Illegal invocation in browser-like strict receiver check", async () => {
  const { strictFetch } = buildMockTransport({ runLimit: 2 });
  const prevFetch = globalThis.fetch;
  globalThis.fetch = strictFetch;
  try {
    // No custom fetchImpl passed — exercises default globalThis.fetch binding directly!
    const client = new MeaFoliaClient("https://meafolia.com");
    const info = await client.discover();
    assert.equal(info.module, "schedule.find_slots");
    assert.equal(client.apiOrigin, "https://api.meafolia.com");

    const r30 = await client.findSlots(WINDOWS, 30, { verifyDiscovery: false });
    assert.deepEqual(r30.slot, { start_minute: 570, end_minute: 600 });

    const r61 = await client.findSlots(WINDOWS, 61, { verifyDiscovery: false });
    assert.equal(r61.reason, "no_overlap");
    assert.equal(r61.slot, null);

    await assert.rejects(
      () => client.findSlots(WINDOWS, 30, { verifyDiscovery: false }),
      (err) => {
        assert.ok(err instanceof MeaFoliaError);
        assert.equal(err.code, "rate_limited");
        assert.equal(err.status, 429);
        assert.equal(err.retryable, true);
        assert.equal(err.retryAfter, 60);
        return true;
      }
    );
  } finally {
    globalThis.fetch = prevFetch;
  }
});

test("rejects foreign catalog hosts, surfaces 503, and enforces timeout", async () => {
  const { routes, strictFetch } = buildMockTransport();
  routes.set("https://meafolia.com/.well-known/api-catalog", {
    status: 200,
    contentType: "application/linkset+json",
    body: {
      linkset: [
        {
          anchor: "https://evil.example/v1/public",
          "service-desc": [{ href: "https://evil.example/openapi.json", type: "application/json" }],
        },
      ],
    },
  });
  await assert.rejects(
    () => new MeaFoliaClient("https://meafolia.com", { fetchImpl: strictFetch }).discover(),
    { code: "unknown_catalog" }
  );

  const svc503 = buildMockTransport({ failRunsStatus: 503 });
  await assert.rejects(
    () => new MeaFoliaClient("https://meafolia.com", { fetchImpl: svc503.strictFetch }).findSlots(WINDOWS, 30),
    (err) => err instanceof MeaFoliaError && err.code === "unavailable" && err.status === 503 && err.retryable === true
  );

  const slow = buildMockTransport({ delayMs: 200 });
  await assert.rejects(
    () => new MeaFoliaClient("https://meafolia.com", { fetchImpl: slow.strictFetch, timeoutMs: 25 }).discover(),
    (err) => err instanceof MeaFoliaError && err.code === "unavailable" && err.retryable === true
  );
});
