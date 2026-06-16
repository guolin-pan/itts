const TOKEN_KEY = "itts.token";

export const auth = {
  get token() {
    return localStorage.getItem(TOKEN_KEY) || "";
  },
  set token(value) {
    if (value) localStorage.setItem(TOKEN_KEY, value);
    else localStorage.removeItem(TOKEN_KEY);
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY);
  },
  get isAuthed() {
    return !!localStorage.getItem(TOKEN_KEY);
  },
};

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === "string" ? detail : (detail?.detail || "request_failed"));
    this.status = status;
    this.detail = detail;
  }
}

async function readBody(res) {
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) {
    try {
      return await res.json();
    } catch {
      return null;
    }
  }
  try {
    return await res.text();
  } catch {
    return null;
  }
}

async function rawRequest(path, opts = {}) {
  const headers = new Headers(opts.headers || {});
  if (auth.token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${auth.token}`);
  }
  const res = await fetch(path, { ...opts, headers });
  if (res.status === 401) {
    auth.clear();
    if (location.hash !== "#/login") {
      location.hash = "#/login";
    }
    throw new ApiError(401, "unauthorized");
  }
  return res;
}

export async function request(path, opts = {}) {
  const res = await rawRequest(path, opts);
  if (!res.ok) {
    const body = await readBody(res);
    throw new ApiError(res.status, body);
  }
  if (res.status === 204) return null;
  return readBody(res);
}

export async function requestJson(path, method, body) {
  return request(path, {
    method,
    headers: { "content-type": "application/json" },
    body: body == null ? undefined : JSON.stringify(body),
  });
}

export async function fetchAudioBlob(path) {
  const res = await rawRequest(path);
  if (!res.ok) {
    const body = await readBody(res);
    throw new ApiError(res.status, body);
  }
  return await res.blob();
}

export const Api = {
  register: (username, password) => requestJson("/api/auth/register", "POST", { username, password }),
  login: async (username, password) => {
    const form = new URLSearchParams();
    form.set("username", username);
    form.set("password", password);
    return request("/api/auth/login", {
      method: "POST",
      headers: { "content-type": "application/x-www-form-urlencoded" },
      body: form.toString(),
    });
  },
  changePassword: (oldPassword, newPassword) =>
    requestJson("/api/auth/change-password", "POST", {
      old_password: oldPassword,
      new_password: newPassword,
    }),
  me: () => request("/api/auth/me"),
  listModels: () => request("/api/models"),
  voicesForModel: (model_id) =>
    request(`/api/models/${encodeURIComponent(model_id)}/voices`),
  listItems: () => request("/api/items"),
  createItem: (text, model_id, voice_id) =>
    requestJson("/api/items", "POST", { text, model_id, voice_id }),
  getItem: (id) => request(`/api/items/${encodeURIComponent(id)}`),
  updateItem: (id, text, model_id, voice_id) =>
    requestJson(`/api/items/${encodeURIComponent(id)}`, "PUT", {
      text,
      model_id,
      voice_id,
    }),
  deleteItem: (id) => request(`/api/items/${encodeURIComponent(id)}`, { method: "DELETE" }),
  itemAudioUrl: (id) => `/api/items/${encodeURIComponent(id)}/audio`,
  itemAudioBlob: (id) => fetchAudioBlob(`/api/items/${encodeURIComponent(id)}/audio`),
};

export function explainError(err) {
  if (!(err instanceof ApiError)) return err?.message || "未知错误";
  const detail = err.detail?.detail || err.detail;
  switch (detail) {
    case "username_taken": return "用户名已被占用。";
    case "invalid_credentials": return "用户名或密码错误。";
    case "new_password_same_as_old": return "新密码不能与当前密码相同。";
    case "voice_not_found": return "所选角色不可用。";
    case "model_not_found": return "所选模型不存在。";
    case "not_found": return "未找到该项。";
    case "audio_not_found": return "音频不存在。";
    case "user_no_longer_exists": return "账号已不存在。";
    case "invalid_token": return "登录已失效，请重新登录。";
    case "unauthorized": return "请先登录。";
    case "update_failed": return "更新失败。";
    default:
      if (typeof detail === "string") {
        if (detail.startsWith("backend_unavailable:")) {
          return "模型暂不可用：" + detail.slice("backend_unavailable:".length).trim();
        }
        if (detail.startsWith("synthesis_failed:")) {
          return "合成失败：" + detail.slice("synthesis_failed:".length).trim();
        }
        return detail;
      }
      if (Array.isArray(detail)) {
        return detail.map((d) => d.msg || JSON.stringify(d)).join("；");
      }
      return `请求失败 (HTTP ${err.status})。`;
  }
}
