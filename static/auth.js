// 공통 인증 헬퍼 — 모든 페이지에서 공유
const TOKEN_KEY = 'fridge_token';

/**
 * XSS 방지용 HTML 이스케이프 헬퍼.
 * innerHTML에 동적 데이터를 삽입할 때 반드시 사용합니다.
 */
function escapeHtml(str) {
  if (str == null) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function getToken() { return localStorage.getItem(TOKEN_KEY); }
function setToken(t) { localStorage.setItem(TOKEN_KEY, t); }
function clearToken() { localStorage.removeItem(TOKEN_KEY); }

async function authFetch(url, opts = {}) {
  const token = getToken();
  const headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
  if (token) headers['Authorization'] = `Bearer ${token}`;
  return fetch(url, { ...opts, headers });
}

async function getMe() {
  if (!getToken()) return null;
  try {
    const res = await authFetch('/auth/me');
    if (!res.ok) { clearToken(); return null; }
    return res.json();
  } catch { return null; }
}

function logout() {
  clearToken();
  window.location.href = '/';
}
