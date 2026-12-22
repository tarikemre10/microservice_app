"""Auth servisinin HTTP şemaları (istek/cevap modelleri) ve ORM → cevap dönüşümü."""

from typing import Annotated

from fd_common.security import Role
from pydantic import BaseModel, EmailStr, Field, StringConstraints

from auth_service.models import User

# Baştaki/sondaki boşluklar kırpılır; yalnızca boşluktan oluşan ad 422 alır.
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: FullName
    role: Role


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: Role

    @classmethod
    def from_model(cls, user: User) -> "UserOut":
        return cls(id=user.id, email=user.email, full_name=user.full_name, role=Role(user.role))


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
