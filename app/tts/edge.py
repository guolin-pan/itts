"""Edge TTS backend.

Uses Microsoft Edge's online text-to-speech engine via the third-party
``edge-tts`` library (https://github.com/rany2/edge-tts). No API key is
required, but an outbound connection to ``speech.platform.bing.com`` is
needed to synthesize audio.

A curated subset of voices is exposed (Mandarin Chinese + American English).
Previews are generated lazily on demand and cached on disk.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path

import edge_tts

from ..config import VOICES_DIR
from ..schemas import Voice
from .base import AbstractTTS

logger = logging.getLogger("itts.edge")


@dataclass(frozen=True)
class _EdgeVoice:
    id: str
    name: str
    description: str
    preview_text: str


_PREVIEW_ZH = "你好，这是声音预览。"
_PREVIEW_YUE = "你好，呢個係聲音預覽。"
_PREVIEW_TW = "你好，這是聲音預覽。"
_PREVIEW_JA = "こんにちは、これは音声プレビューです。"
_PREVIEW_KO = "안녕하세요, 이것은 음성 미리보기입니다."
_PREVIEW_EN = "Hi, this is a voice preview."

_VOICES: list[_EdgeVoice] = [
    # 普通话
    _EdgeVoice(
        id="zh-CN-XiaoxiaoNeural",
        name="晓晓 · 普通话女声",
        description="温暖自然的普通话女声",
        preview_text=_PREVIEW_ZH,
    ),
    _EdgeVoice(
        id="zh-CN-YunxiNeural",
        name="云希 · 普通话男声",
        description="清亮阳光的普通话男声",
        preview_text=_PREVIEW_ZH,
    ),
    _EdgeVoice(
        id="zh-CN-YunyangNeural",
        name="云扬 · 普通话男声",
        description="沉稳的新闻播报风格",
        preview_text=_PREVIEW_ZH,
    ),
    _EdgeVoice(
        id="zh-CN-XiaoyiNeural",
        name="晓伊 · 普通话女声",
        description="活泼年轻的普通话女声",
        preview_text=_PREVIEW_ZH,
    ),
    # 中国方言
    _EdgeVoice(
        id="zh-CN-liaoning-XiaobeiNeural",
        name="晓北 · 东北话女声",
        description="带辽宁口音的东北话",
        preview_text=_PREVIEW_ZH,
    ),
    _EdgeVoice(
        id="zh-CN-shaanxi-XiaoniNeural",
        name="晓妮 · 陕西话女声",
        description="陕西口音的方言女声",
        preview_text=_PREVIEW_ZH,
    ),
    # 粤语 (zh-HK)
    _EdgeVoice(
        id="zh-HK-HiuMaanNeural",
        name="曉曼 · 粤语女声",
        description="香港粤语女声",
        preview_text=_PREVIEW_YUE,
    ),
    _EdgeVoice(
        id="zh-HK-WanLungNeural",
        name="雲龍 · 粤语男声",
        description="香港粤语男声",
        preview_text=_PREVIEW_YUE,
    ),
    # 台湾国语 (zh-TW)
    _EdgeVoice(
        id="zh-TW-HsiaoChenNeural",
        name="曉臻 · 台湾国语女声",
        description="台湾国语女声",
        preview_text=_PREVIEW_TW,
    ),
    _EdgeVoice(
        id="zh-TW-YunJheNeural",
        name="雲哲 · 台湾国语男声",
        description="台湾国语男声",
        preview_text=_PREVIEW_TW,
    ),
    # 日语
    _EdgeVoice(
        id="ja-JP-NanamiNeural",
        name="Nanami · 日语女声",
        description="日本語の女性声優風",
        preview_text=_PREVIEW_JA,
    ),
    _EdgeVoice(
        id="ja-JP-KeitaNeural",
        name="Keita · 日语男声",
        description="日本語男性ナレーター風",
        preview_text=_PREVIEW_JA,
    ),
    # 韩语
    _EdgeVoice(
        id="ko-KR-SunHiNeural",
        name="SunHi · 韩语女声",
        description="한국어 여성 내레이터",
        preview_text=_PREVIEW_KO,
    ),
    _EdgeVoice(
        id="ko-KR-InJoonNeural",
        name="InJoon · 韩语男声",
        description="한국어 남성 내레이터",
        preview_text=_PREVIEW_KO,
    ),
    # 美式英语
    _EdgeVoice(
        id="en-US-JennyNeural",
        name="Jenny · 美式英语女声",
        description="Friendly American English female",
        preview_text=_PREVIEW_EN,
    ),
    _EdgeVoice(
        id="en-US-GuyNeural",
        name="Guy · 美式英语男声",
        description="Warm American English male",
        preview_text=_PREVIEW_EN,
    ),
]

_VOICES_BY_ID: dict[str, _EdgeVoice] = {v.id: v for v in _VOICES}


def _preview_path(voice_id: str) -> Path:
    return VOICES_DIR / f"voice_{voice_id}.mp3"


_MAX_RETRIES = 3
_RETRY_BASE_DELAY = 0.5


async def _synthesize_to_file(
    text: str, voice_id: str, out_path: Path, *, retries: int = _MAX_RETRIES
) -> None:
    """Run edge_tts synthesis and atomically write to ``out_path``.

    Microsoft's WebSocket endpoint occasionally drops connections under load
    (manifests as ``"No audio was received."``). Retry transparently a few
    times with linear backoff before giving up.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        if tmp.exists():
            tmp.unlink()
        try:
            communicate = edge_tts.Communicate(text, voice_id)
            await communicate.save(str(tmp))
            if not tmp.exists() or tmp.stat().st_size == 0:
                raise RuntimeError("edge_tts produced an empty mp3")
            tmp.replace(out_path)
            return
        except Exception as exc:
            last_err = exc
            if attempt >= retries:
                break
            delay = _RETRY_BASE_DELAY * attempt
            logger.warning(
                "edge synth attempt %d/%d for %s failed: %s (retry in %.1fs)",
                attempt, retries, voice_id, exc, delay,
            )
            await asyncio.sleep(delay)
    if tmp.exists():
        tmp.unlink(missing_ok=True)
    assert last_err is not None
    raise last_err


class EdgeTTS(AbstractTTS):
    backend_id = "edge"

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
        return _preview_path(voice_id)

    async def synthesize(self, text: str, voice_id: str, out_path: Path) -> None:
        if not self.has_voice(voice_id):
            raise KeyError(voice_id)
        await _synthesize_to_file(text, voice_id, out_path)

    async def bootstrap_assets(self) -> None:
        VOICES_DIR.mkdir(parents=True, exist_ok=True)
        for v in _VOICES:
            await self._ensure_preview(v)

    async def _ensure_preview(self, v: _EdgeVoice) -> None:
        path = _preview_path(v.id)
        if path.exists() and path.stat().st_size > 0:
            return
        lock = self._preview_locks.setdefault(v.id, asyncio.Lock())
        async with lock:
            if path.exists() and path.stat().st_size > 0:
                return
            try:
                await _synthesize_to_file(v.preview_text, v.id, path)
            except Exception as exc:
                logger.warning(
                    "failed to bootstrap preview for %s: %s", v.id, exc
                )
