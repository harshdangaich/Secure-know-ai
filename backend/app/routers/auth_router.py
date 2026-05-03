from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.deps import get_db, get_current_user
from app.models.db_models import User, UserRole
from app.schemas.auth import Token, UserCreate, UserOut
from app.services.jwt_tokens import create_access_token
from app.services.password import hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/bootstrap", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def bootstrap_admin(payload: UserCreate, session: AsyncSession = Depends(get_db)):
    """Create the initial admin account when no users exist."""
    exists = await session.execute(select(User))
    if exists.scalars().first():
        raise HTTPException(status_code=403, detail="Bootstrap unavailable")
    user = User(
        username=payload.username,
        hashed_password=hash_password(payload.password),
        role=UserRole.admin,
        preferred_locale="",
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


@router.post("/login", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends(), session: AsyncSession = Depends(get_db)):
    res = await session.execute(select(User).where(User.username == form_data.username))
    user = res.scalars().first()
    if not user or not verify_password(form_data.password, user.hashed_password) or user.disabled:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Incorrect username or password")
    token = create_access_token(subject=str(user.id), extra={"role": user.role.value})
    return Token(access_token=token)


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return user


class PreferredLocale(BaseModel):
    locale: str = ""


@router.patch("/me/locale")
async def set_locale(
    payload: PreferredLocale,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    u = await session.get(User, user.id)
    if u is None:
        raise HTTPException(status_code=404, detail="User missing")
    u.preferred_locale = payload.locale
    session.add(u)
    await session.commit()
    await session.refresh(u)
    return {"preferred_locale": u.preferred_locale}
