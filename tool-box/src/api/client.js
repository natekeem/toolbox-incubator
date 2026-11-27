export async function apiRequest(method, url, body) {
  const headers = {};
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }
  const resp = await fetch(url, {
    method,
    headers,
    credentials: 'same-origin',
    cache: 'no-store',
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const payload = await resp.json().catch(() => ({ detail: `HTTP ${resp.status}` }));
  if (!resp.ok) {
    const err = new Error(typeof payload.detail === 'string' ? payload.detail : `HTTP ${resp.status}`);
    err.status = resp.status;
    throw err;
  }
  return payload;
}

export const apiClient = {
  get: (url) => apiRequest('GET', url),
  post: (url, body) => apiRequest('POST', url, body),
  put: (url, body) => apiRequest('PUT', url, body),
  patch: (url, body) => apiRequest('PATCH', url, body),
  delete: (url) => apiRequest('DELETE', url),
};
