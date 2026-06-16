"""Model + voice listing and public preview endpoint.

Routes here are public (no auth) since voice previews are not user-specific.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse

from ..schemas import ModelInfo, Voice
from ..tts import registry

router = APIRouter()


@router.get("", response_model=list[ModelInfo])
async def list_models() -> list[ModelInfo]:
    return [ModelInfo(**m) for m in registry.list_models()]


@router.get("/{model_id}/voices", response_model=list[Voice])
async def list_voices(model_id: str) -> list[Voice]:
    if not registry.has_model(model_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="model_not_found")
    try:
        backend = registry.get_backend(model_id)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"backend_unavailable: {exc}",
        ) from exc
    return backend.list_voices()


@router.get("/{model_id}/voices/{voice_id}/preview")
async def preview(model_id: str, voice_id: str) -> FileResponse:
    if not registry.has_model(model_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="model_not_found")
    try:
        backend = registry.get_backend(model_id)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"backend_unavailable: {exc}",
        ) from exc
    if not backend.has_voice(voice_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="voice_not_found")
    path = backend.preview_path(voice_id)
    if not path.exists():
        try:
            await backend.bootstrap_assets()
        except Exception:
            pass
    if not path.exists():
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="preview_unavailable",
        )
    return FileResponse(
        path,
        media_type="audio/mpeg",
        headers={"Cache-Control": "public, max-age=3600"},
    )
