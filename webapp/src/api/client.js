import { trackRequest } from "../lib/network.js";

const MOCK_MODE = (import.meta.env.VITE_API_MOCKS || "auto").toLowerCase();
const MOCK_DELAY_MS = 350;

export class ApiError extends Error {
  constructor(message, { status = 0, payload = null } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.payload = payload;
  }
}

let onUnauthorized = null;
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn;
}

const rawBody = (body) => body instanceof FormData || body instanceof Blob;

async function send(path, { method = "GET", body, headers, signal } = {}) {
  try {
    return await fetch(path, {
      method,
      credentials: "include",
      signal,
      headers: body instanceof FormData ? headers : { "Content-Type": body instanceof Blob ? "application/octet-stream" : "application/json", ...headers },
      body: body === undefined || rawBody(body) ? body : JSON.stringify(body),
    });
  } catch (err) {
    if (err?.name === "AbortError") throw err;
    throw new ApiError("Không kết nối được máy chủ. Hãy kiểm tra API backend đang chạy.");
  }
}

async function failure(path, response) {
  const payload = await response.json().catch(() => ({}));
  if (response.status === 401 && !path.startsWith("/api/auth/")) onUnauthorized?.();
  return new ApiError(payload.error || payload.detail || `Yêu cầu không thành công (HTTP ${response.status}).`, {
    status: response.status,
    payload,
  });
}

export async function request(path, options = {}) {
  const response = await send(path, options);
  if (!response.ok) throw await failure(path, response);
  return response.json().catch(() => ({}));
}

export function filenameFromDisposition(header) {
  if (!header) return null;
  const star = /filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)/.exec(header);
  if (star) {
    try { return decodeURIComponent(star[1].trim().replace(/^"|"$/g, "")); } catch {  }
  }
  const plain = /filename\s*=\s*"([^"]*)"|filename\s*=\s*([^;]+)/.exec(header);
  const name = plain ? (plain[1] ?? plain[2]).trim() : "";
  return name || null;
}

export async function requestBlob(path, options = {}) {
  const response = await send(path, options);
  if (!response.ok) throw await failure(path, response);
  return { blob: await response.blob(), filename: filenameFromDisposition(response.headers.get("Content-Disposition")) };
}

function fillPath(path, params = {}) {
  return path.replace(/\{(\w+)\}/g, (_, key) => {
    if (params[key] === undefined) throw new Error(`Thiếu tham số đường dẫn "${key}" cho ${path}`);
    return encodeURIComponent(params[key]);
  });
}

function withQuery(path, query) {
  if (!query) return path;
  const qs = new URLSearchParams(
    Object.entries(query).filter(([, v]) => v !== undefined && v !== null && v !== ""),
  ).toString();
  return qs ? `${path}?${qs}` : path;
}

function useMock(implemented) {
  if (MOCK_MODE === "on") return true;
  if (MOCK_MODE === "off") return false;
  return !implemented;
}

function delay(ms, signal) {
  return new Promise((resolve, reject) => {
    const t = setTimeout(resolve, ms);
    signal?.addEventListener("abort", () => {
      clearTimeout(t);
      reject(new DOMException("Aborted", "AbortError"));
    });
  });
}

const CACHE_LIMIT = 200;
const cache = new Map();
const inflight = new Map();

function remember(url, data) {
  cache.delete(url);
  cache.set(url, { data, at: Date.now() });
  if (cache.size > CACHE_LIMIT) cache.delete(cache.keys().next().value);
}

export function cachedAt(url) {
  return cache.get(url)?.at ?? 0;
}

export function endpoint({ method = "GET", path, implemented = false, mock, responseType = "json" }) {
  const binary = responseType === "blob";
  const urlOf = ({ params, query }) => withQuery(fillPath(path, params), query);
  const dispatch = async ({ params, query, body, signal }) => {
    if (useMock(implemented)) {
      if (!mock) throw new ApiError(`Chưa có dữ liệu giả cho ${method} ${path}.`);
      await delay(MOCK_DELAY_MS, signal);
      const data = await mock({ params: params || {}, query: query || {}, body });
      return binary ? data : structuredClone(data);
    }
    return (binary ? requestBlob : request)(urlOf({ params, query }), { method, body, signal });
  };
  const run = async ({ background = false, ...opts }) => {
    const url = method === "GET" && !binary ? urlOf(opts) : null;
    if (url && !background && inflight.has(url)) return structuredClone(await inflight.get(url));
    const done = background ? null : trackRequest(method);
    const promise = dispatch(background ? { ...opts, signal: undefined } : opts);
    if (url && background) inflight.set(url, promise);
    try {
      const data = await promise;
      if (url) remember(url, data);
      else if (!binary) inflight.clear();
      return url ? structuredClone(data) : data;
    } finally {
      done?.();
      if (url && inflight.get(url) === promise) inflight.delete(url);
    }
  };
  const call = (opts = {}) => {
    if (opts.peek) {
      if (method !== "GET" || binary) return undefined;
      const url = urlOf(opts);
      const hit = cache.get(url);
      return { url, data: hit ? structuredClone(hit.data) : undefined };
    }
    return run(opts);
  };
  call.meta = { method, path, implemented };
  call.url = (opts = {}) => urlOf(opts);
  return call;
}

export const apiMockMode = MOCK_MODE;
