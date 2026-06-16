export function tpl(id) {
  const t = document.getElementById(id);
  if (!t) throw new Error(`template ${id} not found`);
  return t.content.firstElementChild.cloneNode(true);
}

export function tplFragment(id) {
  const t = document.getElementById(id);
  if (!t) throw new Error(`template ${id} not found`);
  return t.content.cloneNode(true);
}

let toastTimer = null;
export function showToast(message, { error = false, duration = 2400 } = {}) {
  const el = document.querySelector("[data-toast]");
  if (!el) return;
  el.textContent = message;
  el.classList.toggle("error", error);
  el.hidden = false;
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.hidden = true;
  }, duration);
}

export function confirmDialog({
  title = "确定要继续？",
  message = "",
  okText = "确定",
  cancelText = "取消",
} = {}) {
  return new Promise((resolve) => {
    const dlg = document.getElementById("confirm-dialog");
    if (!dlg || typeof dlg.showModal !== "function") {
      resolve(window.confirm(message || title));
      return;
    }
    dlg.querySelector("[data-title]").textContent = title;
    dlg.querySelector("[data-message]").textContent = message;
    const okBtn = dlg.querySelector('button[value="ok"]');
    const cancelBtn = dlg.querySelector('button[value="cancel"]');
    okBtn.textContent = okText;
    if (cancelBtn) cancelBtn.textContent = cancelText;
    function onClose() {
      dlg.removeEventListener("close", onClose);
      resolve(dlg.returnValue === "ok");
    }
    dlg.addEventListener("close", onClose);
    dlg.returnValue = "";
    dlg.showModal();
  });
}

export function formatTime(ts) {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  const now = new Date();
  const sameDay =
    d.getFullYear() === now.getFullYear() &&
    d.getMonth() === now.getMonth() &&
    d.getDate() === now.getDate();
  if (sameDay) {
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }
  return d.toLocaleDateString([], { year: "numeric", month: "short", day: "2-digit" });
}
