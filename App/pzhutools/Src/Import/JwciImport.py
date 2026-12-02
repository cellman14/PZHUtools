"""jwci（教务）导入封装：课表读取、可见浏览器登录与 DPAPI 凭据。

Import 层唯一入口：App 其它层不直接 import jwci 库。
"""
from __future__ import annotations

from jwci.browser_login import (
    JwciBrowserLoginError,
    is_authenticated_page,
    launch_login_browser,
    save_browser_cookies,
    submit_saved_credentials,
)
from jwci.client import (
    JwciAuthError,
    JwciClient,
    JwciError,
    JwciRequestError,
    load_session_from_cookie_json,
)
from jwci.credentials import (
    JwciCredentialError,
    credentials_exist,
    delete_credentials,
    load_credentials,
    save_credentials,
)
from jwci.parser import (
    ExperimentalSession,
    JwciParseError,
    TheoryCourse,
    expand_daily_schedule,
    parse_week_numbers,
)


class JwciImportError(Exception):
    """jwci 调用失败（未登录/查询异常）。"""


def fetch_schedule(jwci_cookies_path: str, semester: str) -> dict:
    """查询教务理论课表与实验课表。

    返回 {theory: [TheoryCourse], experimental: [ExperimentalSession]}。
    未登录（cookie 文件缺失/失效）抛 JwciImportError；查询失败抛 JwciImportError。
    """
    try:
        session = load_session_from_cookie_json(jwci_cookies_path)
        client = JwciClient(session)
        theory = client.fetch_theory_schedule(semester) or []
        experimental = client.fetch_experimental_schedule(semester) or []
    except JwciAuthError as exc:
        raise JwciImportError(f"教务未登录或登录已失效：{exc}") from exc
    except JwciError as exc:
        raise JwciImportError(f"教务读取失败：{exc}") from exc
    except Exception as exc:  # noqa: BLE001 - Import 层兜底
        raise JwciImportError(f"教务查询失败：{exc}") from exc
    return {"theory": theory, "experimental": experimental}
