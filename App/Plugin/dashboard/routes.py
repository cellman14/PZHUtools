"""DashBoard 插件路由：页面、时间、数据源总览与全部连接管理入口。

响应结构与旧 WebServer 保持一致；登录动作经 ``ctx.accounts``（不碰 vault 细节）。
"""
from __future__ import annotations

from flask import Blueprint, request, send_from_directory

from Core.exceptions import AppError, AuthRequired, ConfigError
from Core.utils.WallClock import now_stamp
from Plugin.base import json_response


def build_blueprint(plugin) -> Blueprint:
    bp = Blueprint("dashboard_routes", __name__)
    static_dir = plugin.static_dir
    accounts = plugin.ctx.accounts

    @bp.get("/")
    def index():
        return send_from_directory(static_dir, "index.html")

    # ── 时间 API ─────────────────────────────────────────────────
    @bp.get("/api/time")
    def api_time():
        """服务器本地时间（面板顶栏时钟以它为准）。"""
        return json_response({"ok": True, **now_stamp()})

    # ── 数据源总览（新增只读）────────────────────────────────────
    @bp.get("/api/sources")
    def api_sources():
        """各数据源能力/就绪态 + 账号凭据状态（只读，不发网络请求）。"""
        return json_response(
            {
                "ok": True,
                "items": plugin.ctx.data.statuses(),
                "accounts": accounts.status(),
            }
        )

    # ── 学习通登录 ───────────────────────────────────────────────
    @bp.post("/api/login/password")
    def api_login_password():
        """JSON: {"username": "…", "password": "…"}，成功后写入 Cookie 并返回 ok。"""
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return json_response({"ok": False, "error": "请求体须为 JSON 对象"}), 400
        username = str(body.get("username") or "").strip()
        password = str(body.get("password") or "")
        if not username or not password:
            return json_response({"ok": False, "error": "请填写账号与密码"}), 400
        try:
            result = accounts.start(
                "xuexitong", "password", username=username, password=password
            )
        except AuthRequired as exc:
            return json_response({"ok": False, "error": str(exc)}), 401
        except ConfigError as exc:
            return json_response({"ok": False, "error": str(exc)}), 400
        except Exception as exc:  # noqa: BLE001 - 未归类失败与旧版一致返回 500
            return json_response(
                {"ok": False, "error": f"登录异常: {type(exc).__name__}: {exc}"}
            ), 500
        return json_response(result)

    @bp.post("/api/qr/start")
    def api_qr_start():
        """生成扫码图；轮询请用 GET /api/qr/poll?token=…"""
        try:
            result = accounts.start("xuexitong", "qr")
        except AppError as exc:
            return json_response({"ok": False, "error": str(exc)}), 500
        except Exception as exc:  # noqa: BLE001 - 与旧版一致返回 500
            return json_response(
                {"ok": False, "error": f"获取二维码失败: {type(exc).__name__}: {exc}"}
            ), 500
        return json_response(result)

    @bp.get("/api/qr/poll")
    def api_qr_poll():
        token = request.args.get("token", "").strip()
        if not token:
            return json_response({"ok": False, "error": "缺少 token"}), 400
        try:
            result = accounts.poll("xuexitong", token)
        except ConfigError as exc:
            return json_response({"ok": False, "error": str(exc)}), 400
        except AppError as exc:
            return json_response({"ok": False, "error": str(exc)}), 502
        except Exception as exc:  # noqa: BLE001 - 轮询接口未知失败按上游错误
            return json_response({"ok": False, "error": str(exc)}), 502
        return json_response(result)

    @bp.post("/api/zx/qr/start")
    def api_zx_qr_start():
        """生成企业微信扫码图；轮询请用 GET /api/zx/qr/poll?token=…"""
        try:
            result = accounts.start("wecom", "qr")
        except AppError as exc:
            return json_response({"ok": False, "error": str(exc)}), 500
        except Exception as exc:  # noqa: BLE001 - 与旧版一致返回 500
            return json_response(
                {"ok": False, "error": f"获取二维码失败: {type(exc).__name__}: {exc}"}
            ), 500
        return json_response(result)

    @bp.get("/api/zx/qr/poll")
    def api_zx_qr_poll():
        """扫码状态轮询；完成时写入 Cookie 与 Token。"""
        token = request.args.get("token", "").strip()
        if not token:
            return json_response({"ok": False, "error": "缺少 token"}), 400
        try:
            result = accounts.poll("wecom", token)
        except ConfigError as exc:
            return json_response({"ok": False, "error": str(exc)}), 400
        except AppError as exc:
            return json_response({"ok": False, "error": str(exc)}), 502
        except Exception as exc:  # noqa: BLE001 - 轮询接口未知失败按上游错误
            return json_response({"ok": False, "error": str(exc)}), 502
        return json_response(result)

    @bp.post("/api/zx/refresh")
    def api_zx_refresh():
        """用 vault 中的登录 Cookie 换发 token；会话失效返回 401 提示扫码。"""
        try:
            result = accounts.refresh("wecom")
        except AuthRequired as exc:
            return json_response({"ok": False, "error": str(exc)}), 401
        except ConfigError as exc:
            return json_response({"ok": False, "error": str(exc)}), 400
        except AppError as exc:
            return json_response({"ok": False, "error": str(exc)}), 502
        return json_response(result)

    # ── 教务登录 ─────────────────────────────────────────────────
    @bp.post("/api/jwci/login/start")
    def api_jwci_login_start():
        """打开教务登录浏览器；有本地凭据时自动填表，验证码留给用户。"""
        body = request.get_json(silent=True)
        body = body if isinstance(body, dict) else {}
        username = str(body.get("username") or "").strip()
        password = str(body.get("password") or "")
        if bool(username) != bool(password):
            return json_response({"ok": False, "error": "账号和密码必须同时填写"}), 400
        try:
            result = accounts.start(
                "academic", "browser", username=username, password=password
            )
        except ConfigError as exc:
            return json_response({"ok": False, "error": str(exc)}), 400
        except AppError as exc:
            return json_response({"ok": False, "error": str(exc)}), 502
        return json_response(result)

    @bp.get("/api/jwci/login/poll")
    def api_jwci_login_poll():
        """检查登录窗口；成功进入教务后保存 Cookie。"""
        token = request.args.get("token", "").strip()
        if not token:
            return json_response({"ok": False, "error": "缺少 token"}), 400
        try:
            result = accounts.poll("academic", token)
        except ConfigError as exc:
            return json_response({"ok": False, "error": str(exc)}), 400
        except AppError as exc:
            return json_response({"ok": False, "error": str(exc)}), 502
        if result.get("expired"):
            return json_response(result), 400
        return json_response(result)

    @bp.delete("/api/jwci/credentials")
    def api_jwci_credentials_delete():
        """删除本地加密保存的教务账密，不影响 Cookie。"""
        accounts.delete_credential("academic", "password")
        return json_response({"ok": True, "configured": False})

    return bp


__all__ = ["build_blueprint"]
