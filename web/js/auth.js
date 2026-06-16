import { Api, auth, explainError } from "./api.js";
import { showToast, tpl } from "./ui.js";

export function renderLogin(main) {
  const node = tpl("tpl-login");
  const tabs = node.querySelectorAll(".tab");
  const formLogin = node.querySelector('[data-form="login"]');
  const formRegister = node.querySelector('[data-form="register"]');
  const errLogin = formLogin.querySelector("[data-error]");
  const errRegister = formRegister.querySelector("[data-error]");

  function activate(name) {
    tabs.forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
    formLogin.hidden = name !== "login";
    formRegister.hidden = name !== "register";
    errLogin.hidden = errRegister.hidden = true;
  }
  tabs.forEach((t) => t.addEventListener("click", () => activate(t.dataset.tab)));
  activate("login");

  formLogin.addEventListener("submit", async (e) => {
    e.preventDefault();
    errLogin.hidden = true;
    const fd = new FormData(formLogin);
    try {
      const res = await Api.login(fd.get("username").trim(), fd.get("password"));
      auth.token = res.access_token;
      location.hash = "#/";
    } catch (err) {
      errLogin.textContent = explainError(err);
      errLogin.hidden = false;
    }
  });

  formRegister.addEventListener("submit", async (e) => {
    e.preventDefault();
    errRegister.hidden = true;
    const fd = new FormData(formRegister);
    try {
      const res = await Api.register(fd.get("username").trim(), fd.get("password"));
      auth.token = res.access_token;
      showToast("欢迎使用 itts！");
      location.hash = "#/";
    } catch (err) {
      errRegister.textContent = explainError(err);
      errRegister.hidden = false;
    }
  });

  main.replaceChildren(node);
}

export function renderAccount(main) {
  const node = tpl("tpl-account");
  const form = node.querySelector('[data-form="change-password"]');
  const errBox = form.querySelector("[data-error]");
  const okBox = form.querySelector("[data-ok]");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errBox.hidden = true;
    okBox.hidden = true;
    const fd = new FormData(form);
    try {
      await Api.changePassword(fd.get("old_password"), fd.get("new_password"));
      okBox.hidden = false;
      form.reset();
    } catch (err) {
      errBox.textContent = explainError(err);
      errBox.hidden = false;
    }
  });
  main.replaceChildren(node);
}
