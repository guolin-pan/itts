"""JSON-backed user store with in-process locking."""
from __future__ import annotations

import asyncio
import json
from typing import Optional

from pydantic import BaseModel

from .config import USERS_FILE


class UserRecord(BaseModel):
    username: str
    password_hash: str


_LOCK = asyncio.Lock()


def _read_all_sync() -> dict[str, UserRecord]:
    if not USERS_FILE.exists():
        return {}
    try:
        raw = json.loads(USERS_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    out: dict[str, UserRecord] = {}
    for entry in raw.get("users", []):
        try:
            rec = UserRecord(**entry)
            out[rec.username] = rec
        except Exception:
            continue
    return out


def _write_all_sync(users: dict[str, UserRecord]) -> None:
    USERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {"users": [u.model_dump() for u in users.values()]}
    tmp = USERS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(USERS_FILE)


async def get(username: str) -> Optional[UserRecord]:
    async with _LOCK:
        return _read_all_sync().get(username)


async def exists(username: str) -> bool:
    async with _LOCK:
        return username in _read_all_sync()


async def add(record: UserRecord) -> bool:
    """Add a new user. Returns False if username already exists."""
    async with _LOCK:
        users = _read_all_sync()
        if record.username in users:
            return False
        users[record.username] = record
        _write_all_sync(users)
        return True


async def update_password(username: str, new_password_hash: str) -> bool:
    async with _LOCK:
        users = _read_all_sync()
        if username not in users:
            return False
        users[username] = UserRecord(username=username, password_hash=new_password_hash)
        _write_all_sync(users)
        return True


async def delete(username: str) -> bool:
    async with _LOCK:
        users = _read_all_sync()
        if username not in users:
            return False
        del users[username]
        _write_all_sync(users)
        return True
