import { Api, explainError } from "./api.js";
import { showToast, tpl } from "./ui.js";

let cachedModels = null;
const cachedVoicesByModel = new Map();

async function loadModels() {
  if (cachedModels) return cachedModels;
  cachedModels = await Api.listModels();
  return cachedModels;
}

async function loadVoicesFor(modelId) {
  if (cachedVoicesByModel.has(modelId)) return cachedVoicesByModel.get(modelId);
  const voices = await Api.voicesForModel(modelId);
  cachedVoicesByModel.set(modelId, voices);
  return voices;
}

export async function renderEditor(main, { itemId } = {}) {
  const node = tpl("tpl-editor");
  node.querySelector("[data-title]").textContent = itemId ? "编辑" : "新建";

  const textArea = node.querySelector("[data-text]");
  const counter = node.querySelector("[data-counter]");
  const modelsEl = node.querySelector("[data-models]");
  const modelWarningEl = node.querySelector("[data-model-warning]");
  const voicesEl = node.querySelector("[data-voices]");
  const generateBtn = node.querySelector("[data-generate]");
  const hint = node.querySelector("[data-hint]");
  const result = node.querySelector("[data-result]");
  const audioEl = result.querySelector("[data-audio]");
  const downloadLink = result.querySelector("[data-download]");

  main.replaceChildren(node);

  function updateCounter() {
    const len = textArea.value.length;
    counter.textContent = `${len} / 2000`;
  }
  textArea.addEventListener("input", updateCounter);
  updateCounter();

  let models = [];
  try {
    models = await loadModels();
  } catch (err) {
    showToast(explainError(err), { error: true });
    return;
  }
  if (!models.length) {
    modelsEl.innerHTML = '<p class="hint">后端未配置任何模型。</p>';
    generateBtn.disabled = true;
    return;
  }

  const firstAvailable = models.find((m) => m.available) || models[0];
  let selectedModel = firstAvailable.id;

  function updateModelWarning() {
    const m = models.find((x) => x.id === selectedModel);
    modelWarningEl.hidden = !(m && m.is_online);
  }
  let selectedVoice = null;
  let voices = [];

  let previewAudio = null;
  let previewVoiceId = null;
  let currentObjectUrl = null;
  let editingId = itemId || null;

  function renderModelCards() {
    modelsEl.replaceChildren(
      ...models.map((m) => {
        const card = tpl("tpl-model-card");
        card.dataset.id = m.id;
        card.querySelector("[data-name]").textContent = m.name;
        card.querySelector("[data-desc]").textContent =
          m.description + (m.available ? "" : ` · ${m.unavailable_reason || "不可用"}`);
        if (m.id === selectedModel) card.classList.add("selected");
        if (!m.available) {
          card.classList.add("unavailable");
          card.disabled = true;
          card.title = m.unavailable_reason || "不可用";
        }
        card.addEventListener("click", async () => {
          if (!m.available || m.id === selectedModel) return;
          selectedModel = m.id;
          modelsEl.querySelectorAll(".model-card").forEach((c) => {
            c.classList.toggle("selected", c.dataset.id === selectedModel);
          });
          updateModelWarning();
          stopPreview();
          resetResult();
          await loadAndRenderVoices();
        });
        return card;
      })
    );
  }

  async function loadAndRenderVoices() {
    voicesEl.innerHTML = '<p class="hint">加载角色中…</p>';
    try {
      voices = await loadVoicesFor(selectedModel);
    } catch (err) {
      voicesEl.innerHTML = `<p class="hint">${explainError(err)}</p>`;
      generateBtn.disabled = true;
      return;
    }
    if (!voices.length) {
      voicesEl.innerHTML = '<p class="hint">该模型未提供角色。</p>';
      generateBtn.disabled = true;
      return;
    }
    selectedVoice = voices[0].id;
    generateBtn.disabled = false;
    renderVoiceCards();
  }

  function renderVoiceCards() {
    voicesEl.replaceChildren(
      ...voices.map((v) => {
        const card = tpl("tpl-voice-card");
        card.dataset.id = v.id;
        card.querySelector("[data-name]").textContent = v.name;
        if (v.id === selectedVoice) card.classList.add("selected");
        card.addEventListener("click", () => {
          selectedVoice = v.id;
          voicesEl.querySelectorAll(".voice-card").forEach((c) => {
            c.classList.toggle("selected", c.dataset.id === selectedVoice);
          });
        });
        const previewSpan = card.querySelector("[data-preview]");
        previewSpan.addEventListener("click", (ev) => {
          ev.stopPropagation();
          playPreview(v);
        });
        return card;
      })
    );
  }

  function stopPreview() {
    if (previewAudio) {
      previewAudio.pause();
      previewAudio.currentTime = 0;
      previewAudio = null;
      previewVoiceId = null;
    }
  }

  function playPreview(voice) {
    if (previewAudio && previewVoiceId === voice.id && !previewAudio.paused) {
      stopPreview();
      return;
    }
    stopPreview();
    previewAudio = new Audio(voice.preview_url);
    previewVoiceId = voice.id;
    previewAudio.play().catch(() => {
      showToast("浏览器阻止了试听播放。", { error: true });
    });
  }

  function resetResult() {
    if (currentObjectUrl) {
      URL.revokeObjectURL(currentObjectUrl);
      currentObjectUrl = null;
    }
    audioEl.removeAttribute("src");
    audioEl.load();
    downloadLink.removeAttribute("href");
    result.hidden = true;
    generateBtn.textContent = "生成";
  }

  async function loadResultAudio(id) {
    if (currentObjectUrl) {
      URL.revokeObjectURL(currentObjectUrl);
      currentObjectUrl = null;
    }
    try {
      const blob = await Api.itemAudioBlob(id);
      currentObjectUrl = URL.createObjectURL(blob);
      audioEl.src = currentObjectUrl;
      downloadLink.href = currentObjectUrl;
      downloadLink.download = `${id}.mp3`;
      result.hidden = false;
      generateBtn.textContent = "重新生成";
    } catch (err) {
      showToast(explainError(err), { error: true });
    }
  }

  renderModelCards();
  updateModelWarning();
  await loadAndRenderVoices();

  if (itemId) {
    try {
      const detail = await Api.getItem(itemId);
      textArea.value = detail.text;
      updateCounter();
      if (detail.has_mp3) {
        await loadResultAudio(itemId);
      }
    } catch (err) {
      showToast(explainError(err), { error: true });
      location.hash = "#/";
      return;
    }
  }

  generateBtn.addEventListener("click", async () => {
    const text = textArea.value.trim();
    if (!text) {
      showToast("请先输入文本。", { error: true });
      return;
    }
    if (!selectedVoice) {
      showToast("请先选择一个角色。", { error: true });
      return;
    }
    generateBtn.disabled = true;
    hint.hidden = false;
    hint.textContent = "正在合成…";
    try {
      let detail;
      if (editingId) {
        detail = await Api.updateItem(editingId, text, selectedModel, selectedVoice);
      } else {
        detail = await Api.createItem(text, selectedModel, selectedVoice);
        editingId = detail.id;
        if (location.hash !== `#/edit/${detail.id}`) {
          history.replaceState(null, "", `#/edit/${detail.id}`);
        }
      }
      hint.textContent = "已就绪。";
      await loadResultAudio(detail.id);
      hint.hidden = true;
    } catch (err) {
      hint.textContent = "";
      hint.hidden = true;
      showToast(explainError(err), { error: true });
    } finally {
      generateBtn.disabled = false;
    }
  });
}
