/**
 * Zero-dependency TypeScript/ESM SDK for MeaFolia public RFC 9727 discovery
 * and anonymous scheduling (Node.js 18+ and modern browsers).
 */

export const SDK_VERSION = "0.1.1";
export const DEFAULT_MODULE = "schedule.find_slots";
export const DEFAULT_VERSION = "1.0.0";

const MAX_INPUT_BYTES = 4096;
const MODULE_RX = /^[a-z][a-z0-9-]{0,30}(?:\.[a-z][a-z0-9_]{0,30}){1,4}$/;
const SEMVER_RX = /^(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}$/;
const TAG_RX = /^[a-z_]{1,32}$/;

export class MeaFoliaError extends Error {
  constructor(code, { status = null, retryable = false, retryAfter = null } = {}) {
    super(code);
    this.name = "MeaFoliaError";
    this.code = code;
    this.status = status;
    this.retryable = Boolean(retryable);
    this.retryAfter = retryAfter;
  }
}

function isLoopbackHost(hostname) {
  return hostname === "::1" || hostname === "[::1]" || /^127\.(?:[0-9]{1,3}\.){2}[0-9]{1,3}$/.test(hostname);
}

function isIpHost(hostname) {
  return hostname.includes(":") || /^[0-9.]+$/.test(hostname);
}

function parseOrigin(raw) {
  if (typeof raw !== "string" || !raw) {
    throw new MeaFoliaError("invalid_origin");
  }
  let u;
  try {
    u = new URL(raw);
  } catch {
    throw new MeaFoliaError("invalid_origin");
  }
  if (
    u.username ||
    u.password ||
    u.search ||
    u.hash ||
    (u.pathname !== "" && u.pathname !== "/")
  ) {
    throw new MeaFoliaError("invalid_origin");
  }
  const okScheme = u.protocol === "https:" || (u.protocol === "http:" && isLoopbackHost(u.hostname));
  if (!okScheme) {
    throw new MeaFoliaError("invalid_origin");
  }
  return { origin: u.origin, protocol: u.protocol, hostname: u.hostname, port: u.port };
}

function trustedApiOrigin(entry, candidateRaw, explicitApi = null) {
  let cand;
  try {
    cand = parseOrigin(candidateRaw);
  } catch {
    return null;
  }
  if (cand.origin === entry.origin) return cand;
  if (explicitApi && cand.origin === explicitApi.origin) return cand;
  if (
    entry.protocol === "https:" &&
    cand.protocol === "https:" &&
    !entry.port &&
    !cand.port &&
    !isIpHost(entry.hostname) &&
    !entry.hostname.endsWith(".invalid") &&
    cand.hostname === "api." + entry.hostname
  ) {
    return cand;
  }
  return null;
}

export function validateSchedulingInput(windows, durationMinutes) {
  if (!Number.isInteger(durationMinutes) || durationMinutes < 1 || durationMinutes > 240) {
    throw new MeaFoliaError("invalid_request");
  }
  if (!Array.isArray(windows) || windows.length < 2 || windows.length > 8) {
    throw new MeaFoliaError("invalid_request");
  }
  const clean = [];
  for (const w of windows) {
    if (!w || typeof w !== "object" || Array.isArray(w)) {
      throw new MeaFoliaError("invalid_request");
    }
    const keys = Object.keys(w);
    if (keys.length !== 2 || !keys.includes("start_minute") || !keys.includes("end_minute")) {
      throw new MeaFoliaError("invalid_request");
    }
    const a = w.start_minute;
    const b = w.end_minute;
    if (!Number.isInteger(a) || !Number.isInteger(b) || a < 0 || b > 1440 || a >= b) {
      throw new MeaFoliaError("invalid_request");
    }
    clean.push({ start_minute: a, end_minute: b });
  }
  return { windows: clean, duration_minutes: durationMinutes };
}

export function findCommonSlot(windows, durationMinutes) {
  const clean = validateSchedulingInput(windows, durationMinutes);
  const start = Math.max(...clean.windows.map((w) => w.start_minute));
  const stop = Math.min(...clean.windows.map((w) => w.end_minute));
  const fits = start + durationMinutes <= stop;
  return {
    module: DEFAULT_MODULE,
    version: DEFAULT_VERSION,
    slot: fits ? { start_minute: start, end_minute: start + durationMinutes } : null,
    reason: fits ? "found" : "no_overlap",
    fee_minor: 0,
  };
}

export class MeaFoliaClient {
  constructor(origin, { apiOrigin = null, timeoutMs = 5000, fetchImpl = undefined } = {}) {
    this._entry = parseOrigin(origin);
    this._explicitApi = apiOrigin ? parseOrigin(apiOrigin) : null;
    this._api = this._explicitApi || this._entry;
    this.origin = this._entry.origin;
    this.apiOrigin = this._api.origin;
    this.timeoutMs = Number(timeoutMs) || 5000;
    const chosen = fetchImpl === undefined ? globalThis.fetch : fetchImpl;
    if (typeof chosen !== "function") {
      throw new MeaFoliaError("fetch_unavailable");
    }
    // Bind native globalThis.fetch so browsers never throw TypeError: Illegal invocation.
    this._fetch = chosen === globalThis.fetch ? chosen.bind(globalThis) : chosen;
  }

  async _requestJsonTarget(baseOrigin, path, { body = null, media = "application/json" } = {}) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutMs);
    const headers = { Accept: media };
    if (body !== null) {
      headers["Content-Type"] = "application/json";
    }
    // Invoke via local binding (not as a method on `this`) to preserve receiver semantics.
    const fetchFn = this._fetch;
    try {
      const resp = await fetchFn(baseOrigin + path, {
        method: body === null ? "GET" : "POST",
        headers,
        body,
        credentials: "omit",
        redirect: "error",
        signal: controller.signal,
      });
      const text = await resp.text();
      if (!resp.ok) {
        const ra = resp.headers.get("retry-after");
        const retryAfter = ra && /^[0-9]+$/.test(ra) ? Number(ra) : null;
        let code =
          resp.status === 400 || resp.status === 413
            ? "invalid_request"
            : resp.status === 404
            ? "not_found"
            : resp.status === 429
            ? "rate_limited"
            : resp.status === 503
            ? "unavailable"
            : "unexpected_status";
        let retryable = resp.status === 429 || resp.status === 503;
        try {
          const parsed = JSON.parse(text);
          if (parsed && typeof parsed.code === "string") {
            code = parsed.code;
            if (typeof parsed.retryable === "boolean") retryable = parsed.retryable;
          }
        } catch {
          // ignore non-JSON error body
        }
        throw new MeaFoliaError(code, { status: resp.status, retryable, retryAfter });
      }
      const ctype = (resp.headers.get("content-type") || "").split(";", 1)[0].trim().toLowerCase();
      if (ctype !== media) {
        throw new MeaFoliaError("invalid_response", { status: resp.status });
      }
      let data;
      try {
        data = JSON.parse(text);
      } catch {
        throw new MeaFoliaError("invalid_response", { status: resp.status });
      }
      if (!data || typeof data !== "object" || Array.isArray(data)) {
        throw new MeaFoliaError("invalid_response", { status: resp.status });
      }
      return data;
    } catch (err) {
      if (err instanceof MeaFoliaError) throw err;
      throw new MeaFoliaError("unavailable", { retryable: true });
    } finally {
      clearTimeout(timer);
    }
  }

  async _requestJson(path, opts = {}) {
    return this._requestJsonTarget(this.apiOrigin, path, opts);
  }

  async listModules(tag) {
    let path = "/v1/public/modules";
    if (tag !== undefined && tag !== null && tag !== "") {
      if (typeof tag !== "string" || !TAG_RX.test(tag)) {
        throw new MeaFoliaError("invalid_request");
      }
      path += "?tag=" + tag;
    }
    const data = await this._requestJson(path);
    if (!Array.isArray(data.modules)) {
      throw new MeaFoliaError("invalid_response");
    }
    return data.modules;
  }

  async discover({ module = DEFAULT_MODULE, version = DEFAULT_VERSION } = {}) {
    const index = await this._requestJsonTarget(this.origin, "/.well-known/api-catalog", {
      media: "application/linkset+json",
    });
    const matched = [];
    if (Array.isArray(index.linkset)) {
      for (const row of index.linkset) {
        if (!row || typeof row.anchor !== "string" || !row.anchor.endsWith("/v1/public")) continue;
        const cand = trustedApiOrigin(
          this._entry,
          row.anchor.slice(0, -"/v1/public".length),
          this._explicitApi
        );
        if (cand) matched.push({ row, cand });
      }
    }
    if (matched.length !== 1) {
      throw new MeaFoliaError("unknown_catalog");
    }
    const { row: linkRow, cand: apiTarget } = matched[0];
    const desc = linkRow["service-desc"];
    if (!Array.isArray(desc) || desc.length !== 1 || desc[0].href !== apiTarget.origin + "/openapi.json") {
      throw new MeaFoliaError("unknown_description");
    }

    const spec = await this._requestJsonTarget(apiTarget.origin, "/openapi.json");
    const serverUrl = spec?.servers?.[0]?.url;
    if (typeof serverUrl !== "string" || serverUrl.replace(/\/+$/, "") !== apiTarget.origin) {
      throw new MeaFoliaError("unexpected_server");
    }
    const modOp = spec?.paths?.["/v1/public/modules"]?.get;
    const runOp = spec?.paths?.["/v1/public/runs"]?.post;
    if (
      modOp?.operationId !== "searchPublic" ||
      !Array.isArray(modOp?.security) ||
      modOp.security.length !== 0 ||
      runOp?.operationId !== "runPublic" ||
      !Array.isArray(runOp?.security) ||
      runOp.security.length !== 0
    ) {
      throw new MeaFoliaError("changed_contract");
    }

    this._api = apiTarget;
    this.apiOrigin = apiTarget.origin;

    const modules = await this.listModules("scheduling");
    const found = modules.filter((m) => m && m.module === module && m.version === version);
    if (found.length !== 1) {
      throw new MeaFoliaError("not_found");
    }
    const info = found[0];
    if (
      info.operation !== "runPublic" ||
      info.effect !== "none" ||
      info.data_class !== "minute_offsets_only" ||
      info.fee_minor !== 0
    ) {
      throw new MeaFoliaError("policy_mismatch");
    }
    return info;
  }

  async findSlots(
    windows,
    durationMinutes,
    { module = DEFAULT_MODULE, version = DEFAULT_VERSION, verifyDiscovery = true } = {}
  ) {
    if (typeof module !== "string" || !MODULE_RX.test(module)) {
      throw new MeaFoliaError("invalid_request");
    }
    if (typeof version !== "string" || !SEMVER_RX.test(version)) {
      throw new MeaFoliaError("invalid_request");
    }
    const input = validateSchedulingInput(windows, durationMinutes);
    const body = JSON.stringify({ module, version, input });
    if (new TextEncoder().encode(body).length > MAX_INPUT_BYTES) {
      throw new MeaFoliaError("invalid_request");
    }
    if (verifyDiscovery) {
      await this.discover({ module, version });
    }
    const data = await this._requestJson("/v1/public/runs", { body });
    if (
      data.module !== module ||
      data.version !== version ||
      data.fee_minor !== 0 ||
      (data.reason !== "found" && data.reason !== "no_overlap")
    ) {
      throw new MeaFoliaError("invalid_response");
    }
    if (data.reason === "found" && (!data.slot || typeof data.slot.start_minute !== "number")) {
      throw new MeaFoliaError("invalid_response");
    }
    if (data.reason === "no_overlap" && data.slot !== null) {
      throw new MeaFoliaError("invalid_response");
    }
    return data;
  }
}
