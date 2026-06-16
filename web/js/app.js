import { Api, auth, explainError } from "./api.js";
import { renderAccount, renderLogin } from "./auth.js";
import { renderEditor } from "./editor.js";
import { renderHome } from "./home.js";
import { showToast, tplFragment } from "./ui.js";

const root = document.getElementById("app");
let shellMain = null;
let currentUser = null;

function mountShell() {
  if (shellMain && root.contains(shellMain)) return shellMain;
  const fragment = tplFragment("tpl-shell");
  root.replaceChildren(fragment);
  shellMain = root.querySelector(".main");
  bindUserMenu();
  return shellMain;
}

function mountAuthShell() {
  shellMain = null;
  const wrap = document.createElement("div");
  root.replaceChildren(wrap);
  return wrap;
}

function bindUserMenu() {
  const avatar = root.querySelector("[data-avatar]");
  const dropdown = root.querySelector("[data-dropdown]");
  if (!avatar || !dropdown) return;
  avatar.addEventListener("click", (e) => {
    e.stopPropagation();
    const willShow = dropdown.hidden;
    dropdown.hidden = !willShow;
    avatar.setAttribute("aria-expanded", String(willShow));
  });
  dropdown.addEventListener("click", (e) => {
    const item = e.target.closest("[data-dropdown-account], [data-dropdown-logout]");
    if (!item) return;
    dropdown.hidden = true;
    avatar.setAttribute("aria-expanded", "false");
    if (item.matches("[data-dropdown-logout]")) {
      auth.clear();
      currentUser = null;
      location.hash = "#/login";
    }
  });
}

document.addEventListener("click", (e) => {
  const dropdown = root.querySelector("[data-dropdown]");
  if (!dropdown || dropdown.hidden) return;
  const userMenu = root.querySelector(".user-menu");
  if (!userMenu || !userMenu.contains(e.target)) {
    dropdown.hidden = true;
    const avatar = root.querySelector("[data-avatar]");
    if (avatar) avatar.setAttribute("aria-expanded", "false");
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  const dropdown = root.querySelector("[data-dropdown]");
  if (dropdown && !dropdown.hidden) {
    dropdown.hidden = true;
    const avatar = root.querySelector("[data-avatar]");
    if (avatar) avatar.setAttribute("aria-expanded", "false");
  }
});

function setActiveNav(name) {
  if (!root.querySelector(".topbar")) return;
  root.querySelectorAll(".nav a").forEach((a) => {
    a.classList.toggle("active", a.dataset.nav === name);
  });
}

function updateUserMenu() {
  if (!root.querySelector(".topbar") || !currentUser) return;
  const letter = root.querySelector("[data-avatar-letter]");
  if (letter) letter.textContent = currentUser.charAt(0).toUpperCase();
  const usernameEl = root.querySelector("[data-dropdown-username]");
  if (usernameEl) usernameEl.textContent = `@${currentUser}`;
}

function parseHash() {
  const raw = (location.hash || "#/").replace(/^#/, "");
  const parts = raw.split("/").filter(Boolean);
  if (parts.length === 0) return { name: "home" };
  if (parts[0] === "login") return { name: "login" };
  if (parts[0] === "new") return { name: "new" };
  if (parts[0] === "edit" && parts[1]) return { name: "edit", id: decodeURIComponent(parts[1]) };
  if (parts[0] === "account") return { name: "account" };
  return { name: "home" };
}

async function ensureUser() {
  if (!auth.isAuthed) {
    currentUser = null;
    return null;
  }
  if (currentUser) return currentUser;
  try {
    const me = await Api.me();
    currentUser = me.username;
    return currentUser;
  } catch {
    currentUser = null;
    auth.clear();
    return null;
  }
}

async function route() {
  const r = parseHash();

  if (r.name === "login") {
    const wrap = mountAuthShell();
    renderLogin(wrap);
    return;
  }

  const user = await ensureUser();
  if (!user) {
    location.hash = "#/login";
    return;
  }

  const main = mountShell();
  updateUserMenu();

  switch (r.name) {
    case "new":
      setActiveNav("new");
      try {
        await renderEditor(main);
      } catch (err) {
        showToast(explainError(err), { error: true });
      }
      break;
    case "edit":
      setActiveNav("home");
      try {
        await renderEditor(main, { itemId: r.id });
      } catch (err) {
        showToast(explainError(err), { error: true });
      }
      break;
    case "account":
      setActiveNav(null);
      renderAccount(main);
      break;
    case "home":
    default:
      setActiveNav("home");
      try {
        await renderHome(main);
      } catch (err) {
        showToast(explainError(err), { error: true });
      }
      break;
  }
}

window.addEventListener("hashchange", route);
window.addEventListener("DOMContentLoaded", () => {
  if (!location.hash) location.hash = "#/";
  route();
});

if (document.readyState !== "loading") {
  if (!location.hash) location.hash = "#/";
  route();
}
