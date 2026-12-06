export const state = { user: null, csrf: null, meta: { categories: [], campuses: [], conditions: [] } };

export async function api(path, { method = 'GET', data, headers = {}, file = null } = {}) {
  const options = { method, credentials: 'same-origin', headers: { ...headers } };
  if (state.csrf) options.headers['X-CSRF-Token'] = state.csrf;
  if (file) options.body = file;
  else if (data !== undefined || method !== 'GET') {
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(data ?? {});
  }
  let response;
  try { response = await fetch('/api/v1' + path, options); }
  catch { throw new Error('暂时无法连接服务，请检查后端是否已经启动。'); }
  let payload;
  try { payload = await response.json(); }
  catch { throw new Error('服务没有返回有效数据，请检查数据库与服务状态。'); }
  if (!response.ok) {
    const error = new Error(payload.error?.message || '操作未能完成，请稍后重试');
    error.status = response.status; error.code = payload.error?.code;
    throw error;
  }
  return payload;
}

export async function session() {
  const result = await api('/auth/session');
  state.user = result.data.user;
  state.csrf = result.data.csrf_token;
}

export function needLogin() {
  if (!state.user) { location.hash = '#/login'; return false; }
  return true;
}
