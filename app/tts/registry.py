"""Multi-backend TTS registry.

Models are exposed as a first-class concept to the API and frontend so the
user can switch synthesis engines at request time. Each backend declares
its display info plus a cheap availability check (e.g., whether heavy
optional dependencies are importable).

Heavy backends are imported lazily so the application can start cheaply
when they are not active.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable

from ..config import settings
from .base import AbstractTTS

logger = logging.getLogger("itts.registry")


@dataclass(frozen=True)
class _Spec:
    id: str
    name: str
    description: str
    factory: Callable[[], AbstractTTS]
    check: Callable[[], str | None]
    is_online: bool


def _check_always_ok() -> str | None:
    return None


def _check_orpheus() -> str | None:
    """Verify the orpheus optional extra is importable."""
    for mod in ("torch", "snac", "lameenc", "numpy"):
        try:
            __import__(mod)
        except ImportError:
            return f"missing dependency '{mod}'; run: uv sync --extra orpheus"
    return None


def _make_edge() -> AbstractTTS:
    from .edge import EdgeTTS

    return EdgeTTS()


def _make_orpheus() -> AbstractTTS:
    from .orpheus import OrpheusTTS

    return OrpheusTTS()


_SPECS: dict[str, _Spec] = {
    "edge": _Spec(
        id="edge",
        name="Edge TTS · 在线",
        description="微软 Edge 在线 TTS，多语种 16 个角色",
        factory=_make_edge,
        check=_check_always_ok,
        is_online=True,
    ),
    "orpheus": _Spec(
        id="orpheus",
        name="Orpheus · 本地",
        description="本地 Ollama + SNAC，英语 8 个角色",
        factory=_make_orpheus,
        check=_check_orpheus,
        is_online=False,
    ),
}

_instances: dict[str, AbstractTTS] = {}


def default_model_id() -> str:
    raw = (settings.TTS_BACKEND or "edge").lower()
    return raw if raw in _SPECS else "edge"


def list_models() -> list[dict]:
    """Return public model info for the API."""
    out: list[dict] = []
    for spec in _SPECS.values():
        reason = spec.check()
        out.append(
            {
                "id": spec.id,
                "name": spec.name,
                "description": spec.description,
                "available": reason is None,
                "unavailable_reason": reason,
                "is_online": spec.is_online,
            }
        )
    return out


def has_model(model_id: str) -> bool:
    return model_id in _SPECS


def get_backend(model_id: str) -> AbstractTTS:
    """Return the (cached) backend instance for ``model_id``.

    Raises:
        KeyError: unknown model id.
        RuntimeError: backend is registered but currently unavailable.
    """
    if model_id not in _SPECS:
        raise KeyError(model_id)
    if model_id in _instances:
        return _instances[model_id]
    spec = _SPECS[model_id]
    reason = spec.check()
    if reason is not None:
        raise RuntimeError(reason)
    backend = spec.factory()
    _instances[model_id] = backend
    return backend


async def bootstrap_default_assets() -> None:
    """Lazily warm the default backend's voice previews."""
    model_id = default_model_id()
    try:
        backend = get_backend(model_id)
    except Exception as exc:
        logger.warning("default model %s not available: %s", model_id, exc)
        return
    try:
        await backend.bootstrap_assets()
    except Exception as exc:
        logger.warning("bootstrap %s failed: %s", model_id, exc)


# Backwards-compatible shims (legacy names used by other modules in this
# codebase before the multi-model refactor):
def get_tts() -> AbstractTTS:  # pragma: no cover - legacy
    return get_backend(default_model_id())


async def bootstrap_tts_assets() -> None:  # pragma: no cover - legacy
    await bootstrap_default_assets()
