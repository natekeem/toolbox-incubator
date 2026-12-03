// DEV HARNESS / TARGET CONTRACT MIRROR — 공통 API 클라이언트
// Target ToolBox contract: get, getBlob, post, patch, put, del, download + default export
// - Bearer 토큰 자동 첨부 (`tb.token`)
// - 401 시 저장값 정리 후 `/login` 리다이렉트 (공개 경로 `/p/*`, `/embed/*`, `/links/*`, `/login` 예외)
// - 403/404/기타 응답 `detail` 파싱 후 `err.status` 부착하여 throw

const BACKEND_URL =
  (typeof import.meta !== 'undefined' && import.meta.env && import.meta.env.VITE_BACKEND_URL) ||
  (typeof process !== 'undefined' && process.env && process.env.REACT_APP_BACKEND_URL) ||
  '';

const TOKEN_STORAGE_KEY = 'tb.token';
const PUBLIC_PREFIXES = ['/p/', '/embed/', '/links/', '/login'];

function isPublicPath(pathname) {
  return PUBLIC_PREFIXES.some((prefix) => pathname.startsWith(prefix));
}

function resolveUrl(url) {
  if (/^https?:\/\//i.test(url)) return url;
  return `${BACKEND_URL}${url}`;
}

function buildHeaders(extraHeaders = {}, hasBody = false) {
  const headers = { ...extraHeaders };
  if (hasBody && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  try {
    const token = window.localStorage.getItem(TOKEN_STORAGE_KEY);
    if (token && !headers.Authorization) {
      headers.Authorization = `Bearer ${token}`;
    }
  } catch {
    // ignore storage access errors
  }
  return headers;
}

function handleUnauthorized() {
  try {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // ignore
  }
  if (typeof window !== 'undefined' && !isPublicPath(window.location.pathname)) {
    const next = encodeURIComponent(window.location.pathname + window.location.search);
    window.location.assign(`/login?next=${next}`);
  }
}

async function request(method, url, body, options = {}) {
  const hasBody = body !== undefined && !(body instanceof FormData);
  const resp = await fetch(resolveUrl(url), {
    method,
    headers: buildHeaders(options.headers, hasBody),
    credentials: 'same-origin',
    cache: 'no-store',
    body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
  });

  if (resp.status === 401 && !options.skipAuthRedirect) {
    handleUnauthorized();
  }

  if (options.asBlob) {
    if (!resp.ok) {
      const err = new Error(`HTTP ${resp.status}`);
      err.status = resp.status;
      throw err;
    }
    return resp.blob();
  }

  const payload = await resp.json().catch(() => ({ detail: `HTTP ${resp.status}` }));
  if (!resp.ok) {
    const msg =
      typeof payload?.detail === 'string'
        ? payload.detail
        : typeof payload?.message === 'string'
        ? payload.message
        : `HTTP ${resp.status}`;
    const err = new Error(msg);
    err.status = resp.status;
    throw err;
  }
  return payload;
}

export function setAuthToken(token) {
  try {
    if (token) window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
    else window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // ignore
  }
}

export const get = (url, options) => request('GET', url, undefined, options);
export const getBlob = (url, options) => request('GET', url, undefined, { ...options, asBlob: true });
export const post = (url, body, options) => request('POST', url, body, options);
export const patch = (url, body, options) => request('PATCH', url, body, options);
export const put = (url, body, options) => request('PUT', url, body, options);
export const del = (url, options) => request('DELETE', url, undefined, options);

export async function download(url, filename = 'download') {
  const blob = await getBlob(url);
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

const client = {
  get,
  getBlob,
  post,
  patch,
  put,
  del,
  download,
};

export const apiClient = {
  ...client,
  delete: del,
};

export default client;
