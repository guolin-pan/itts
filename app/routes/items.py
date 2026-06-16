"""User-owned item routes: list, create, read, update, delete, audio."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse

from .. import storage
from ..schemas import (
    ItemCreateRequest,
    ItemDetail,
    ItemSummary,
    ItemUpdateRequest,
)
from ..security import get_current_username
from ..tts import registry as tts_registry
from ..tts.base import AbstractTTS

router = APIRouter()


def _resolve_backend(model_id: str) -> AbstractTTS:
    if not tts_registry.has_model(model_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="model_not_found"
        )
    try:
        return tts_registry.get_backend(model_id)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"backend_unavailable: {exc}",
        ) from exc


@router.get("", response_model=list[ItemSummary])
async def list_items(username: str = Depends(get_current_username)) -> list[ItemSummary]:
    return storage.list_items(username)


@router.post("", response_model=ItemDetail, status_code=status.HTTP_201_CREATED)
async def create_item(
    body: ItemCreateRequest,
    username: str = Depends(get_current_username),
) -> ItemDetail:
    backend = _resolve_backend(body.model_id)
    if not backend.has_voice(body.voice_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="voice_not_found")
    paths = storage.create_item(username, body.text)
    try:
        await backend.synthesize(body.text, body.voice_id, paths.mp3)
    except Exception as exc:
        storage.delete_item(username, paths.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"synthesis_failed: {exc}",
        ) from exc
    detail = storage.get_item(username, paths.id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="missing_after_create")
    return detail


@router.get("/{item_id}", response_model=ItemDetail)
async def get_item(
    item_id: str,
    username: str = Depends(get_current_username),
) -> ItemDetail:
    try:
        detail = storage.get_item(username, item_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found")
    return detail


@router.put("/{item_id}", response_model=ItemDetail)
async def update_item(
    item_id: str,
    body: ItemUpdateRequest,
    username: str = Depends(get_current_username),
) -> ItemDetail:
    backend = _resolve_backend(body.model_id)
    if not backend.has_voice(body.voice_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="voice_not_found")
    try:
        paths = storage.write_text(username, item_id, body.text)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    try:
        await backend.synthesize(body.text, body.voice_id, paths.mp3)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"synthesis_failed: {exc}",
        ) from exc
    detail = storage.get_item(username, item_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="missing_after_update")
    return detail


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(
    item_id: str,
    username: str = Depends(get_current_username),
) -> None:
    try:
        ok = storage.delete_item(username, item_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found")


@router.get("/{item_id}/audio")
async def get_audio(
    item_id: str,
    username: str = Depends(get_current_username),
) -> FileResponse:
    try:
        paths = storage.paths_for(username, item_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not paths.mp3.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="audio_not_found")
    return FileResponse(
        paths.mp3,
        media_type="audio/mpeg",
        filename=f"{item_id}.mp3",
    )
