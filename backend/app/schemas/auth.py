from pydantic import BaseModel, Field

from app.models.db_models import UserRole


class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=8, max_length=128)


class ManagedUserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.user


class UserOut(BaseModel):
    id: int
    username: str
    role: UserRole
    preferred_locale: str

    model_config = {"from_attributes": True}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
