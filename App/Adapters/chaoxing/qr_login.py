"""
超星 Web 扫码登录：从 passport 登录页取 uuid/enc，轮询 getauthstatus，成功后 Session 带 Cookie。

参考：CxKitty ``cxapi/api.py``（须使用桌面浏览器 UA 访问登录页）。
"""

from __future__ import annotations

import time
from typing import Any

import requests
from bs4 import BeautifulSoup

from .session import DEFAULT_UA, SessionError, save_session_to_cookies_file, check_session

PAGE_LOGIN = "https://passport2.chaoxing.com/login"
API_QRCREATE = "https://passport2.chaoxing.com/createqr"
API_QRLOGIN = "https://passport2.chaoxing.com/getauthstatus"


class QRLoginError(SessionError):
    """扫码流程失败（取消、过期等）。"""


class QRExpiredError(QRLoginError):
    """二维码已失效，需重新生成。"""


def prepare_qr_login() -> tuple[requests.Session, str, str, bytes]:
    """
    新建会话，拉取登录页参数并激活二维码接口。

    Returns:
        ``(session, uuid, enc, qr_png_bytes)``
    """
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": DEFAULT_UA,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
    )
    r = session.get(PAGE_LOGIN, timeout=30)
    if r.status_code != 200:
        raise SessionError(f"无法打开登录页 HTTP {r.status_code}")
    soup = BeautifulSoup(r.text, "lxml")
    uuid_el = soup.find("input", id="uuid")
    enc_el = soup.find("input", id="enc")
    if not uuid_el or not enc_el:
        raise SessionError("登录页未找到 uuid/enc，页面结构可能已变更")
    qr_uuid = str(uuid_el.get("value") or "").strip()
    enc = str(enc_el.get("value") or "").strip()
    if not qr_uuid or not enc:
        raise SessionError("uuid 或 enc 为空")

    r2 = session.get(API_QRCREATE, params={"uuid": qr_uuid, "fid": -1}, timeout=30)
    if r2.status_code != 200:
        raise SessionError(f"激活二维码失败 HTTP {r2.status_code}")
    png = r2.content
    if len(png) < 8 or png[:4] != b"\x89PNG":
        raise SessionError("二维码接口未返回 PNG 图片")
    return session, qr_uuid, enc, png


def poll_qr_login_once(session: requests.Session, uuid: str, enc: str) -> dict[str, Any]:
    """POST 一次 ``getauthstatus``，返回 JSON。"""
    r = session.post(
        API_QRLOGIN,
        data={"enc": enc, "uuid": uuid},
        timeout=30,
    )
    r.raise_for_status()
    try:
        return r.json()
    except Exception as e:
        raise SessionError(f"getauthstatus 非 JSON: {e}") from e


def is_qr_login_ok(data: dict[str, Any]) -> bool:
    st = data.get("status")
    return st is True or st == "true" or st == 1


def wait_qr_login(
    session: requests.Session,
    uuid: str,
    enc: str,
    *,
    interval: float = 2.0,
    timeout: float = 180.0,
) -> None:
    """
    轮询直到扫码确认成功。成功后会话内已有登录 Cookie。

    Raises:
        QRExpiredError: 二维码过期（需重新 ``prepare_qr_login``）
        QRLoginError: 用户取消等终态
        TimeoutError: 超时
    """
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        data = poll_qr_login_once(session, uuid, enc)
        if is_qr_login_ok(data):
            return
        mes = str(data.get("mes") or "")
        typ = str(data.get("type") or "")
        if "失效" in mes or typ == "2":
            raise QRExpiredError("二维码已失效，请重新运行以获取新码")
        if typ == "6" or "取消" in mes:
            raise QRLoginError(mes or "用户取消登录")
        time.sleep(interval)
    raise TimeoutError(f"扫码超时（{timeout:.0f} 秒内未完成确认）")


def run_qr_login_and_save(path: str, *, open_image: bool = True) -> None:
    """
    完整 CLI：生成二维码、可选打开图片、轮询、校验并写入 cookie 文件。

    Args:
        path: 写入 ``chaoxing_cookies.json`` 路径
        open_image: Windows 下尝试用系统查看器打开临时 PNG
    """
    session, uuid, enc, png = prepare_qr_login()

    tmp_path = None
    if open_image:
        import os
        import tempfile

        fd, tmp_path = tempfile.mkstemp(suffix=".png", prefix="cx_qr_")
        try:
            os.write(fd, png)
        finally:
            os.close(fd)
        if os.name == "nt":
            os.startfile(tmp_path)  # type: ignore[attr-defined]
        else:
            import subprocess

            subprocess.Popen(["xdg-open", tmp_path], close_fds=True)

    print("请使用【学习通手机 APP】扫描已打开的二维码（或手动打开临时 PNG）完成登录。")
    if tmp_path:
        print(f"二维码文件: {tmp_path}")

    try:
        wait_qr_login(session, uuid, enc)
    finally:
        if tmp_path:
            try:
                import os

                os.unlink(tmp_path)
            except OSError:
                pass

    check_session(session)
    save_session_to_cookies_file(session, path)
    print(f"登录成功，已保存 Cookie 到: {path}")
