const BASE = "/api/v1";

export function getToken() {
  try {
    return localStorage.getItem("token");
  } catch {
    return null;
  }
}

export function setToken(token) {
  try {
    if (token) localStorage.setItem("token", token);
    else localStorage.removeItem("token");
  } catch {
    /* хранилище недоступно */
  }
}

function errorText(data) {
  const d = data && data.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((e) => e.msg).join("; ");
  return "Ошибка запроса";
}

/** Единый HTTP-клиент: подставляет токен, при 401 возвращает на экран входа. */
export async function api(path, { method = "GET", body, form } = {}) {
  const headers = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let payload;
  if (form) {
    payload = form;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const res = await fetch(BASE + path, { method, headers, body: payload });
  if (res.status === 401 && !path.startsWith("/auth/")) {
    setToken(null);
    window.location.href = "/login";
    throw new Error("Сессия истекла, войдите заново");
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error(errorText(data));
  return data;
}

/** Скачивание файла сдачи (нужен заголовок Authorization, поэтому через fetch). */
export async function downloadSubmission(id) {
  const res = await fetch(`${BASE}/submissions/${id}/file`, {
    headers: { Authorization: `Bearer ${getToken()}` },
  });
  if (!res.ok) throw new Error("Не удалось скачать файл");
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  const cd = res.headers.get("content-disposition") || "";
  const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd);
  a.href = url;
  a.download = m ? decodeURIComponent(m[1]) : `work_${id}`;
  a.click();
  URL.revokeObjectURL(url);
}

export const fmtDate = (s) => (s ? new Date(s).toLocaleString("ru-RU") : "—");
