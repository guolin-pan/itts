"""Authentication routes: register / login / change password / me."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from .. import users
from ..schemas import (
    ChangePasswordRequest,
    MeResponse,
    RegisterRequest,
    TokenResponse,
)
from ..security import (
    create_access_token,
    get_current_username,
    hash_password,
    verify_password,
)
from ..users import UserRecord

router = APIRouter()


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(req: RegisterRequest) -> TokenResponse:
    record = UserRecord(username=req.username, password_hash=hash_password(req.password))
    if not await users.add(record):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="username_taken")
    return TokenResponse(access_token=create_access_token(record.username))


@router.post("/login", response_model=TokenResponse)
async def login(form: OAuth2PasswordRequestForm = Depends()) -> TokenResponse:
    user = await users.get(form.username)
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenResponse(access_token=create_access_token(user.username))


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    req: ChangePasswordRequest,
    username: str = Depends(get_current_username),
) -> None:
    user = await users.get(username)
    if not user or not verify_password(req.old_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_credentials",
        )
    if req.old_password == req.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="new_password_same_as_old",
        )
    new_hash = hash_password(req.new_password)
    ok = await users.update_password(username, new_hash)
    if not ok:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="update_failed")


@router.get("/me", response_model=MeResponse)
async def me(username: str = Depends(get_current_username)) -> MeResponse:
    return MeResponse(username=username)
