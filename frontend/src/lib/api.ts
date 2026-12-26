export const API_BASE: string = (import.meta as any).env?.VITE_API_BASE || '';

let token = '';
try { token = localStorage.getItem('mediflow_token') || ''; } catch { /* storage unavailable */ }
let onUnauthorized: () => void = () => {};

export const getToken = () => token;
export function setToken(t: string) {
  token = t;
  try { t ? localStorage.setItem('mediflow_token', t) : localStorage.removeItem('mediflow_token'); } catch { /* ignore */ }
}
export function setUnauthorizedHandler(fn: () => void) { onUnauthorized = fn; }

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) { super(message); this.status = status; }
}

function explain(data: any, status: number): string {
  const d = data?.detail;
  if (Array.isArray(d)) return d.map((x: any) => `${(x.loc || []).slice(1).join('.') || 'field'}: ${x.msg}`).join('; ');
  if (typeof d === 'string') return d;
  if (status === 0) return 'Cannot reach the MediFlow server. Check that the backend is running.';
  return `Request failed (${status})`;
}

async function request(url: string, options: RequestInit & { json?: any; form?: FormData } = {}) {
  const headers: Record<string, string> = { ...(options.headers as any) };
  if (token) headers.Authorization = `Bearer ${token}`;
  let body: any = options.body;
  if (options.json !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(options.json); }
  if (options.form) body = options.form;
  let res: Response;
  try { res = await fetch(`${API_BASE}${url}`, { ...options, headers, body }); }
  catch { throw new ApiError(explain(null, 0), 0); }
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && token && !url.includes('/auth/login')) { onUnauthorized(); }
  if (!res.ok) throw new ApiError(explain(data, res.status), res.status);
  return data;
}

export const api = (path: string, o: any = {}) => request(`/api/v1${path}`, o);
export const legacy = (path: string, o: any = {}) => request(path, o);
export const get = (path: string) => api(path);
export const post = (path: string, json: any = {}) => api(path, { method: 'POST', json });
export const patch = (path: string, json: any = {}) => api(path, { method: 'PATCH', json });
export const put = (path: string, json: any = {}) => api(path, { method: 'PUT', json });
export const upload = (path: string, form: FormData) => api(path, { method: 'POST', form });

export async function downloadAttachment(id: string, name: string) {
  const res = await fetch(`${API_BASE}/api/v1/attachments/${id}/download`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!res.ok) throw new ApiError('Unable to download this document. You may not have access to it.', res.status);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement('a'); a.href = url; a.download = name; a.click(); URL.revokeObjectURL(url);
}

export function wsUrl(path: string) {
  const base = API_BASE || window.location.origin;
  return base.replace(/^http/, 'ws') + path + `?token=${encodeURIComponent(token)}`;
}
