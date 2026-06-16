"""Orpheus TTS backend.

Synthesizes speech locally by streaming SNAC audio tokens from a quantized
Orpheus model running under Ollama, then decoding those tokens through the
SNAC neural codec into a 24 kHz waveform that is finally MP3-encoded with
LAME.

To enable:
    1. Run an Ollama daemon and pull the Orpheus model:
           ollama pull sematre/orpheus:ft-en-3b-q8_0
    2. Install heavy dependencies:
           uv sync --extra orpheus
    3. Set ``TTS_BACKEND=orpheus`` in ``.env``.

The heavy deps (``torch``, ``snac``, ``numpy``, ``lameenc``) are imported
lazily so this module can be safely loaded even when Orpheus is not the
active backend.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from ..config import VOICES_DIR, settings
from ..schemas import Voice
from .base import AbstractTTS

logger = logging.getLogger("itts.orpheus")

CUSTOM_TOKEN_PREFIX = "<custom_token_"
DEFAULT_SAMPLE_RATE = 24000
MAX_CHUNK_CHARS = 400


@dataclass(frozen=True)
class _OrpheusVoice:
    id: str
    name: str
    description: str
    preview_text: str


_PREVIEW_TEXT = "Hi, this is a voice preview."

_VOICES: list[_OrpheusVoice] = [
    _OrpheusVoice("tara", "Tara · 默认英语女声", "Calm female narrator", _PREVIEW_TEXT),
    _OrpheusVoice("leah", "Leah · 英语女声", "Warm female speaker", _PREVIEW_TEXT),
    _OrpheusVoice("jess", "Jess · 英语女声", "Bright female speaker", _PREVIEW_TEXT),
    _OrpheusVoice("mia", "Mia · 英语女声", "Gentle female speaker", _PREVIEW_TEXT),
    _OrpheusVoice("zoe", "Zoe · 英语女声", "Cheerful female speaker", _PREVIEW_TEXT),
    _OrpheusVoice("leo", "Leo · 英语男声", "Confident male speaker", _PREVIEW_TEXT),
    _OrpheusVoice("dan", "Dan · 英语男声", "Casual male speaker", _PREVIEW_TEXT),
    _OrpheusVoice("zac", "Zac · 英语男声", "Energetic male speaker", _PREVIEW_TEXT),
]
_VOICES_BY_ID: dict[str, _OrpheusVoice] = {v.id: v for v in _VOICES}


def _split_text(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    sentences = re.split(r"(?<=[.!?。！？\n])\s*", text)
    sentences = [s.strip() for s in sentences if s.strip()]
    chunks: list[str] = []
    cur = ""
    for s in sentences:
        if len(cur) + len(s) + 1 > max_chars and cur:
            chunks.append(cur.strip())
            cur = s
        else:
            cur = (cur + " " + s) if cur else s
    if cur.strip():
        chunks.append(cur.strip())
    if not chunks:
        chunks = [text[i : i + max_chars] for i in range(0, len(text), max_chars)]
    return chunks


def _generate_tokens(prompt: str, voice: str, temperature: float) -> list[str]:
    """Stream Orpheus audio tokens from Ollama via the OpenAI-compat /v1/completions."""
    formatted = f"<|audio|>{voice}: {prompt}<|eot_id|>"
    payload = json.dumps(
        {
            "model": settings.ORPHEUS_MODEL,
            "prompt": formatted,
            "max_tokens": 8192,
            "temperature": temperature,
            "top_p": 0.9,
            "repeat_penalty": 1.1,
            "stream": True,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        settings.OLLAMA_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    tokens: list[str] = []
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            for line in resp:
                line_str = line.decode("utf-8").strip()
                if not line_str.startswith("data: "):
                    continue
                data_str = line_str[6:]
                if data_str.strip() == "[DONE]":
                    break
                try:
                    data = json.loads(data_str)
                    text = data["choices"][0].get("text", "")
                except (json.JSONDecodeError, KeyError, IndexError):
                    continue
                if CUSTOM_TOKEN_PREFIX not in text:
                    continue
                for part in text.split(">"):
                    p = part.strip()
                    if p.startswith(CUSTOM_TOKEN_PREFIX):
                        tokens.append(p + ">")
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"cannot reach ollama at {settings.OLLAMA_URL}: {exc}"
        ) from exc
    return tokens


def _token_to_id(s: str, idx: int) -> int | None:
    if CUSTOM_TOKEN_PREFIX not in s:
        return None
    last_start = s.rfind(CUSTOM_TOKEN_PREFIX)
    last = s[last_start:]
    if not (last.startswith(CUSTOM_TOKEN_PREFIX) and last.endswith(">")):
        return None
    try:
        n = int(last[len(CUSTOM_TOKEN_PREFIX) : -1])
    except ValueError:
        return None
    return n - 10 - ((idx % 7) * 4096)


def _tokens_to_audio(token_strings: list[str], decoder, device):  # type: ignore[no-untyped-def]
    import torch

    ids: list[int] = []
    count = 0
    for ts in token_strings:
        tid = _token_to_id(ts, count)
        if tid is not None and tid > 0:
            ids.append(tid)
            count += 1
    if len(ids) < 7:
        return None
    n = len(ids) // 7
    ids = ids[: n * 7]

    c0 = torch.zeros(n, dtype=torch.int32, device=device)
    c1 = torch.zeros(n * 2, dtype=torch.int32, device=device)
    c2 = torch.zeros(n * 4, dtype=torch.int32, device=device)
    for j in range(n):
        i = j * 7
        c0[j] = ids[i]
        c1[j * 2] = ids[i + 1]
        c1[j * 2 + 1] = ids[i + 4]
        c2[j * 4] = ids[i + 2]
        c2[j * 4 + 1] = ids[i + 3]
        c2[j * 4 + 2] = ids[i + 5]
        c2[j * 4 + 3] = ids[i + 6]
    codes = [c0.unsqueeze(0), c1.unsqueeze(0), c2.unsqueeze(0)]
    if any(torch.any(c < 0) or torch.any(c > 4096) for c in codes):
        logger.warning("dropping chunk: token id out of range")
        return None
    with torch.inference_mode():
        audio = decoder.decode(codes)
    return audio.cpu().numpy().squeeze()


def _trim_silence(audio_np, native_rate: int, threshold: float):  # type: ignore[no-untyped-def]
    """Trim leading and trailing low-amplitude regions.

    Uses a short rolling-max envelope so brief speech onsets are preserved.
    """
    import numpy as np

    if audio_np.size == 0 or threshold <= 0:
        return audio_np
    win = max(1, native_rate // 100)  # ~10 ms windows
    n = len(audio_np)
    abs_audio = np.abs(audio_np.astype(np.float32))
    # Sliding window max via stride trick approximation; cheap chunked variant:
    frames = abs_audio[: (n // win) * win].reshape(-1, win)
    if frames.size == 0:
        return audio_np
    envelope = frames.max(axis=1)
    above = envelope > threshold
    if not above.any():
        return audio_np
    first = int(np.argmax(above))
    last = int(len(above) - 1 - np.argmax(above[::-1]))
    # Leave 80 ms of pre/post padding to avoid abrupt cuts.
    pad = max(1, int(native_rate * 0.08))
    start = max(0, first * win - pad)
    end = min(n, (last + 1) * win + pad)
    return audio_np[start:end]


def _encode_mp3(audio_np, out_path: Path, sample_rate: int) -> None:  # type: ignore[no-untyped-def]
    import lameenc
    import numpy as np

    out_path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(audio_np, -1.0, 1.0) * 32767).astype(np.int16).tobytes()
    enc = lameenc.Encoder()
    enc.set_bit_rate(192)
    enc.set_in_sample_rate(int(sample_rate))
    enc.set_channels(1)
    enc.set_quality(2)
    data = enc.encode(pcm) + enc.flush()
    if not data:
        raise RuntimeError("lameenc produced empty mp3")
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(out_path)


_decoder_lock = Lock()
_decoder_state: dict[str, object] = {
    "decoder": None,
    "device": None,
    "native_rate": None,
}


def _get_decoder():  # type: ignore[no-untyped-def]
    if _decoder_state["decoder"] is not None:
        return (
            _decoder_state["decoder"],
            _decoder_state["device"],
            int(_decoder_state["native_rate"]),  # type: ignore[arg-type]
        )
    with _decoder_lock:
        if _decoder_state["decoder"] is None:
            import torch
            from snac import SNAC

            device = "cuda" if torch.cuda.is_available() else "cpu"
            logger.info(
                "loading SNAC decoder from %s on %s",
                settings.ORPHEUS_SNAC_PATH,
                device,
            )
            decoder = SNAC.from_pretrained(settings.ORPHEUS_SNAC_PATH).eval().to(device)
            native_rate = getattr(decoder, "sampling_rate", None) or DEFAULT_SAMPLE_RATE
            logger.info("SNAC native sampling_rate=%s", native_rate)
            _decoder_state["decoder"] = decoder
            _decoder_state["device"] = device
            _decoder_state["native_rate"] = int(native_rate)
    return (
        _decoder_state["decoder"],
        _decoder_state["device"],
        int(_decoder_state["native_rate"]),  # type: ignore[arg-type]
    )


def _synthesize_blocking(text: str, voice_id: str, out_path: Path) -> None:
    """Run the full Orpheus pipeline synchronously. Caller wraps in to_thread."""
    import numpy as np

    decoder, device, native_rate = _get_decoder()
    chunks = _split_text(text)
    pieces = []
    temperature = float(settings.ORPHEUS_TEMPERATURE)
    for chunk in chunks:
        toks = _generate_tokens(chunk, voice_id, temperature)
        audio = _tokens_to_audio(toks, decoder, device)
        if audio is not None and len(audio) > 0:
            pieces.append(audio)
    if not pieces:
        raise RuntimeError("orpheus produced no audio")
    combined = np.concatenate(pieces)

    # Trim trailing/leading silence padding that the model often emits.
    threshold = float(settings.ORPHEUS_TRIM_SILENCE_THRESHOLD)
    if threshold > 0:
        before = len(combined)
        combined = _trim_silence(combined, native_rate, threshold)
        after = len(combined)
        if after < before:
            logger.debug(
                "trimmed silence: %d → %d samples (%.0fms)",
                before, after, (before - after) / native_rate * 1000,
            )

    # Apply speed factor by re-tagging the sample rate at encode time.
    # >1.0 -> faster playback (and slightly higher pitch).
    speed = float(settings.ORPHEUS_SPEED_FACTOR)
    if speed <= 0:
        speed = 1.0
    encode_rate = int(round(native_rate * speed))
    _encode_mp3(combined, out_path, encode_rate)


class OrpheusTTS(AbstractTTS):
    backend_id = "orpheus"

    def __init__(self) -> None:
        self._preview_locks: dict[str, asyncio.Lock] = {}

    def list_voices(self) -> list[Voice]:
        return [
            Voice(
                id=v.id,
                name=v.name,
                description=v.description,
                preview_url=f"/api/models/{self.backend_id}/voices/{v.id}/preview",
            )
            for v in _VOICES
        ]

    def has_voice(self, voice_id: str) -> bool:
        return voice_id in _VOICES_BY_ID

    def preview_path(self, voice_id: str) -> Path:
        if not self.has_voice(voice_id):
            raise KeyError(voice_id)
        return VOICES_DIR / f"voice_orpheus_{voice_id}.mp3"

    async def synthesize(self, text: str, voice_id: str, out_path: Path) -> None:
        if not self.has_voice(voice_id):
            raise KeyError(voice_id)
        await asyncio.to_thread(_synthesize_blocking, text, voice_id, out_path)

    async def bootstrap_assets(self) -> None:
        VOICES_DIR.mkdir(parents=True, exist_ok=True)
        for v in _VOICES:
            await self._ensure_preview(v)

    async def _ensure_preview(self, v: _OrpheusVoice) -> None:
        path = self.preview_path(v.id)
        if path.exists() and path.stat().st_size > 0:
            return
        lock = self._preview_locks.setdefault(v.id, asyncio.Lock())
        async with lock:
            if path.exists() and path.stat().st_size > 0:
                return
            try:
                await asyncio.to_thread(
                    _synthesize_blocking, v.preview_text, v.id, path
                )
            except Exception as exc:
                logger.warning(
                    "failed to bootstrap orpheus preview for %s: %s", v.id, exc
                )
