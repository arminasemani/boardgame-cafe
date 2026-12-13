from typing import Optional, Literal
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, EmailStr, model_validator

class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: Optional[str] = None
    full_name: str = Field(..., min_length=2, max_length=100)
    role: Literal["admin", "manager", "staff", "salon"] = "staff"
    is_active: bool = True

class UserCreate(UserBase):
    password: str = Field(..., min_length=6)

class UserUpdate(BaseModel):
    email: Optional[str] = None
    full_name: Optional[str] = None
    role: Optional[Literal["admin", "manager", "staff", "salon"]] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(None, min_length=6)

class UserOut(UserBase):
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

class LoginRequest(BaseModel):
    username: str
    password: str

    @model_validator(mode="before")
    @classmethod
    def parse_nested_login(cls, values):
        if isinstance(values, dict):
            u = values.get('username')
            if isinstance(u, dict):
                return {
                    'username': str(u.get('username', '')),
                    'password': str(u.get('password', '') or values.get('password', ''))
                }
        return values

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut

class TokenPayload(BaseModel):
    sub: Optional[str] = None
    role: Optional[str] = None
    exp: Optional[int] = None
