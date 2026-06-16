import { Api, explainError } from "./api.js";
import { confirmDialog, formatTime, showToast, tpl } from "./ui.js";

export async function renderHome(main) {
  const node = tpl("tpl-home");
  const grid = node.querySelector("[data-grid]");
  const empty = node.querySelector("[data-empty]");
  main.replaceChildren(node);

  let items;
  try {
    items = await Api.listItems();
  } catch (err) {
    showToast(explainError(err), { error: true });
    return;
  }

  if (!items.length) {
    empty.hidden = false;
    grid.hidden = true;
    return;
  }
  empty.hidden = true;
  grid.hidden = false;
  grid.replaceChildren(...items.map((it) => buildCard(it, () => renderHome(main))));
}

function buildCard(item, refresh) {
  const card = tpl("tpl-card");
  card.dataset.id = item.id;
  const text = item.text_preview || "(empty)";
  card.querySelector("[data-text]").textContent = text;
  card.querySelector("[data-meta]").textContent = formatTime(item.created_at);

  const audioEl = card.querySelector("[data-audio]");
  let audioObjectUrl = null;
  let isLoadingAudio = false;
  let isPlaying = false;

  const playBtn = card.querySelector('[data-act="play"]');
  const downloadBtn = card.querySelector('[data-act="download"]');
  const editBtn = card.querySelector('[data-act="edit"]');
  const deleteBtn = card.querySelector('[data-act="delete"]');

  if (!item.has_mp3) {
    playBtn.disabled = true;
    downloadBtn.classList.add("disabled");
    downloadBtn.setAttribute("aria-disabled", "true");
    downloadBtn.removeAttribute("href");
  }

  editBtn.href = `#/edit/${encodeURIComponent(item.id)}`;

  async function ensureAudioLoaded() {
    if (audioObjectUrl) return audioObjectUrl;
    if (isLoadingAudio) return null;
    isLoadingAudio = true;
    try {
      const blob = await Api.itemAudioBlob(item.id);
      audioObjectUrl = URL.createObjectURL(blob);
      audioEl.src = audioObjectUrl;
      return audioObjectUrl;
    } catch (err) {
      showToast(explainError(err), { error: true });
      return null;
    } finally {
      isLoadingAudio = false;
    }
  }

  playBtn.addEventListener("click", async () => {
    if (!item.has_mp3) return;
    if (isPlaying) {
      audioEl.pause();
      return;
    }
    const url = await ensureAudioLoaded();
    if (!url) return;
    try {
      await audioEl.play();
    } catch (err) {
      showToast("浏览器阻止了自动播放。", { error: true });
    }
  });

  function setPlayIcon(name) {
    const useEl = playBtn.querySelector("use");
    if (useEl) useEl.setAttribute("href", `#i-${name}`);
  }

  audioEl.addEventListener("play", () => {
    isPlaying = true;
    setPlayIcon("pause");
    playBtn.title = "暂停";
  });
  audioEl.addEventListener("pause", () => {
    isPlaying = false;
    setPlayIcon("play");
    playBtn.title = "播放";
  });
  audioEl.addEventListener("ended", () => {
    isPlaying = false;
    setPlayIcon("play");
    playBtn.title = "播放";
  });

  downloadBtn.addEventListener("click", async (e) => {
    if (!item.has_mp3) {
      e.preventDefault();
      return;
    }
    e.preventDefault();
    try {
      const blob = await Api.itemAudioBlob(item.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${item.id}.mp3`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch (err) {
      showToast(explainError(err), { error: true });
    }
  });

  deleteBtn.addEventListener("click", async () => {
    const ok = await confirmDialog({
      title: "删除这条记录？",
      message: `「${text}」将被永久移除。`,
      okText: "删除",
      cancelText: "取消",
    });
    if (!ok) return;
    try {
      await Api.deleteItem(item.id);
      showToast("已删除。");
      if (audioObjectUrl) URL.revokeObjectURL(audioObjectUrl);
      refresh();
    } catch (err) {
      showToast(explainError(err), { error: true });
    }
  });

  return card;
}
