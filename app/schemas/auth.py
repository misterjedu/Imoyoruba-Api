from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    display_name: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class AuthResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: str


class RegisterResponse(BaseModel):
    user_id: str
    confirmation_required: bool = False
    access_token: str | None = None
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr
    redirect_to: str = Field(min_length=1)


class ResetPasswordRequest(BaseModel):
    access_token: str = Field(min_length=1)
    password: str = Field(min_length=8)


class MessageResponse(BaseModel):
    message: str
