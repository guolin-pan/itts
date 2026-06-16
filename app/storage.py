"""Per-user item storage on the filesystem.

Layout:
    data/users/<username>/<id16>/<id16>.txt
    data/users/<username>/<id16>/<id16>.mp3
"""
from __future__ import annotations

import os
import re
import secrets
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .config import USERS_DIR
from .schemas import ItemDetail, ItemSummary

ID_RE = re.compile(r"^[A-Za-z0-9_-]{16}$")
PREVIEW_LEN = 100
_WHITESPACE_RE = re.compile(r"\s+")


def _new_id() -> str:
    while True:
        token = secrets.token_urlsafe(16).replace("-", "_")[:16]
        if ID_RE.match(token):
            return token


def _user_root(username: str) -> Path:
    if not username or "/" in username or ".." in username or "\\" in username:
        raise ValueError("invalid_username")
    return USERS_DIR / username


def _item_dir(username: str, item_id: str) -> Path:
    if not ID_RE.match(item_id):
        raise ValueError("invalid_id")
    root = _user_root(username).resolve()
    candidate = (root / item_id).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("path_escape") from exc
    return candidate


def ensure_user_root(username: str) -> Path:
    root = _user_root(username)
    root.mkdir(parents=True, exist_ok=True)
    return root


@dataclass
class ItemPaths:
    id: str
    dir: Path
    txt: Path
    mp3: Path


def paths_for(username: str, item_id: str) -> ItemPaths:
    d = _item_dir(username, item_id)
    return ItemPaths(id=item_id, dir=d, txt=d / f"{item_id}.txt", mp3=d / f"{item_id}.mp3")


def _truncate_preview(text: str) -> str:
    """Build a single-line, length-bounded card preview.

    Newlines, tabs and runs of spaces are collapsed to a single space so the
    preview stays compact in the UI even when the source text contains lots of
    formatting. The result is trimmed to ``PREVIEW_LEN`` characters; if the
    original was longer, an ellipsis is appended.
    """
    cleaned = _WHITESPACE_RE.sub(" ", text).strip()
    if not cleaned:
        return ""
    if len(cleaned) <= PREVIEW_LEN:
        return cleaned
    return cleaned[:PREVIEW_LEN].rstrip() + "..."


def list_items(username: str) -> list[ItemSummary]:
    root = _user_root(username)
    if not root.exists():
        return []
    out: list[ItemSummary] = []
    for entry in root.iterdir():
        if not entry.is_dir() or not ID_RE.match(entry.name):
            continue
        txt = entry / f"{entry.name}.txt"
        mp3 = entry / f"{entry.name}.mp3"
        if not txt.exists():
            continue
        try:
            text = txt.read_text(encoding="utf-8")
        except OSError:
            continue
        out.append(
            ItemSummary(
                id=entry.name,
                text_preview=_truncate_preview(text),
                has_mp3=mp3.exists(),
                created_at=entry.stat().st_mtime,
            )
        )
    out.sort(key=lambda i: i.created_at, reverse=True)
    return out


def get_item(username: str, item_id: str) -> Optional[ItemDetail]:
    p = paths_for(username, item_id)
    if not p.txt.exists():
        return None
    try:
        text = p.txt.read_text(encoding="utf-8")
    except OSError:
        return None
    return ItemDetail(
        id=item_id,
        text=text,
        has_mp3=p.mp3.exists(),
        created_at=p.dir.stat().st_mtime,
    )


def create_item(username: str, text: str) -> ItemPaths:
    ensure_user_root(username)
    item_id = _new_id()
    while (_user_root(username) / item_id).exists():
        item_id = _new_id()
    p = paths_for(username, item_id)
    p.dir.mkdir(parents=True, exist_ok=False)
    p.txt.write_text(text, encoding="utf-8")
    return p


def write_text(username: str, item_id: str, text: str) -> ItemPaths:
    p = paths_for(username, item_id)
    if not p.dir.exists():
        raise FileNotFoundError("item_not_found")
    p.txt.write_text(text, encoding="utf-8")
    os.utime(p.dir, None)
    return p


def delete_item(username: str, item_id: str) -> bool:
    p = paths_for(username, item_id)
    if not p.dir.exists():
        return False
    shutil.rmtree(p.dir)
    return True
