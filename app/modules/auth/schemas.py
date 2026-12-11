from pydantic import BaseModel, EmailStr, Field, field_validator
from uuid import UUID
from datetime import datetime
from app.core.security import BCRYPT_MAX_BYTES

# O que o usuário PRECISA ENVIAR para se registrar
class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        if len(value.encode("utf-8")) > BCRYPT_MAX_BYTES:
            raise ValueError(f"A senha pode ter no máximo {BCRYPT_MAX_BYTES} bytes.")
        return value

# O que a API vai RETORNAR para o usuário
class UserResponse(BaseModel):
    id: UUID
    email: EmailStr
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True

# O que a API devolve quando o login dá certo
class Token(BaseModel):
    access_token: str
    token_type: str

# Os dados que ficam escondidos dentro do crachá (vamos guardar o ID do usuário lá)
class TokenData(BaseModel):
    user_id: UUID | None = None