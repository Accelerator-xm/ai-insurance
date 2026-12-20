from app.common.schemas import BaseSchema


class LoginRequest(BaseSchema):
    """登录请求"""
    username: str
    password: str


class RegisterRequest(LoginRequest):
    """注册请求"""
    email: str


class UserProfile(BaseSchema):
    """我的保障页面展示的用户资料"""
    id: int
    username: str
    display_name: str | None


class UserResponse(UserProfile):
    """用户响应"""
    email: str


class AuthResponse(BaseSchema):
    """认证响应"""
    access_token: str
    token_type: str = "Bearer"
    user: UserResponse


class LogoutResponse(BaseSchema):
    """退出登录响应"""
    ok: bool = True
