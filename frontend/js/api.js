export const state = { user: null, csrf: null, meta: { categories: [], campuses: [], conditions: [] } };

export async function api(path, { method = 'GET', data, headers = {}, file = null, signal } = {}) {
  const requestToken = state.csrf;
  const options = { method, credentials: 'same-origin', headers: { ...headers }, signal };
  if (requestToken) options.headers['X-CSRF-Token'] = requestToken;
  if (file) options.body = file;
  else if (data !== undefined || method !== 'GET') {
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(data ?? {});
  }
  let response;
  try { response = await fetch('/api/v1' + path, options); }
  catch (error) {
    if (signal?.aborted) throw error;
    throw new Error('暂时无法连接服务，请检查后端是否已经启动。');
  }
  let payload;
  try { payload = await response.json(); }
  catch { throw new Error('服务没有返回有效数据，请检查数据库与服务状态。'); }
  if (!response.ok) {
    const error = new Error(payload.error?.message || '操作未能完成，请稍后重试');
    error.status = response.status; error.code = payload.error?.code;
    if (error.code === 'unauthenticated' && !signal?.aborted && state.user && state.csrf === requestToken) {
      state.user = null;
      state.csrf = null;
      needLogin();
    }
    throw error;
  }
  return payload;
}

export async function session() {
  const result = await api('/auth/session');
  state.user = result.data.user;
  state.csrf = result.data.csrf_token;
}

export function siteDestination(value) {
  if (typeof value !== 'string' || value.length > 800) return '#/';
  const allowed = /^#\/(?:(?:items|publish|orders|messages)(?:\/[1-9]\d*)?|selling|favorites|profile|notifications|admin(?:\/[a-z]+)?)?(?:\?[^#]*)?$/;
  return allowed.test(value) ? value : '#/';
}

export function needLogin() {
  if (state.user) return true;
  if (/^#\/(?:login|register)(?:\?|$)/.test(location.hash)) return false;
  const destination = siteDestination(location.hash);
  state.returnView = {destination, scroll: window.scrollY};
  location.hash = '#/login?' + new URLSearchParams({next: destination});
  return false;
}
