"""应用异常层级：外部异常在 Data/Accounts 边界翻译成这套类型。

路由层只按 ``status`` 与 ``payload()`` 映射响应，不解析底层库的异常文本。
"""
from __future__ import annotations


class AppError(Exception):
    """应用内可预期错误；``status`` 是 HTTP 语义的建议状态码。"""

    status = 500
    code = "app_error"

    def __init__(self, message: str = "", *, cause: BaseException | None = None) -> None:
        text = message or self.__class__.__name__
        super().__init__(text)
        self.message = text
        self.cause = cause

    def payload(self) -> dict:
        return {"ok": False, "error": self.message, "code": self.code}


class AuthRequired(AppError):
    """登录态缺失或已失效：需要用户重新登录。"""

    status = 401
    code = "auth_required"


class AuthExpired(AuthRequired):
    """已保存的凭据被上游明确拒绝：区别于「还没登录」，后台刷新不能当作成功跳过。"""

    status = 401
    code = "auth_required"


class UpstreamError(AppError):
    """上游站点/接口失败：网络、改版、限流或返回不可解析。"""

    status = 502
    code = "upstream_error"


class CaptchaRequired(AppError):
    """上游要求图片验证码：自动请求无法继续，需要用户稍后重试或重新登录。"""

    status = 400
    code = "captcha_required"


class ConfigError(AppError):
    """配置缺失或非法：学期未指定、路径不可写等。"""

    status = 500
    code = "config_error"


class MigrationError(AppError):
    """数据库迁移失败：结构升级或旧数据导入未完成，已回滚到迁移前状态。"""

    status = 500
    code = "migration_error"


__all__ = [
    "AppError",
    "AuthExpired",
    "AuthRequired",
    "CaptchaRequired",
    "UpstreamError",
    "ConfigError",
    "MigrationError",
]
