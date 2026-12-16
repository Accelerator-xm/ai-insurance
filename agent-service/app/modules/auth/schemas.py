from app.common.schemas import BaseSchema


class LoginRequest(BaseSchema):
    """登录请求"""
    username: str
    password: str


class RegisterRequest(LoginRequest):
    """注册请求"""
    email: str


class UserResponse(BaseSchema):
    """用户响应"""
    id: int
    username: str
    email: str
    display_name: str | None


class AuthResponse(BaseSchema):
    """认证响应"""
    access_token: str
    token_type: str = "Bearer"
    user: UserResponse


class LogoutResponse(BaseSchema):
    """退出登录响应"""
    ok: bool = True
