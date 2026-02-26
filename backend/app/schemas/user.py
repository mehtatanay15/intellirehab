from pydantic import BaseModel, EmailStr
from typing import Optional

class UserCreate(BaseModel):
    fullName: str
    email: EmailStr
    password: str
    dateOfBirth: Optional[str] = None
    gender: Optional[str] = None
    phoneNumber: Optional[str] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user_id: str
    onboarding_complete: bool = False
    fullName: Optional[str] = None
    email: Optional[str] = None
    
class TokenData(BaseModel):
    email: str | None = None
