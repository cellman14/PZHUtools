"""Windows-protected storage for the local JWCi login credentials."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from pathlib import Path


class JwciCredentialError(RuntimeError):
    """The local credential store could not be read or written."""


if os.name == "nt":
    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

    _CRYPTPROTECT_UI_FORBIDDEN = 0x1
    _crypt_protect = ctypes.windll.crypt32.CryptProtectData
    _crypt_protect.argtypes = [
        ctypes.POINTER(_Blob),
        wintypes.LPCWSTR,
        ctypes.POINTER(_Blob),
        wintypes.LPVOID,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(_Blob),
    ]
    _crypt_protect.restype = wintypes.BOOL
    _crypt_unprotect = ctypes.windll.crypt32.CryptUnprotectData
    _crypt_unprotect.argtypes = [
        ctypes.POINTER(_Blob),
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_Blob),
        wintypes.LPVOID,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(_Blob),
    ]
    _crypt_unprotect.restype = wintypes.BOOL
    _local_free = ctypes.windll.kernel32.LocalFree
    _local_free.argtypes = [wintypes.HLOCAL]
    _local_free.restype = wintypes.HLOCAL


def _protect(data: bytes) -> bytes:
    if os.name != "nt":
        raise JwciCredentialError("自动保存教务密码目前只支持 Windows 本机加密")
    source = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source_blob = _Blob(len(data), source)
    result_blob = _Blob()
    if not _crypt_protect(
        ctypes.byref(source_blob),
        "PZHUtools JWCi credentials",
        None,
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(result_blob),
    ):
        raise JwciCredentialError("Windows 无法加密教务密码")
    try:
        return ctypes.string_at(result_blob.pbData, result_blob.cbData)
    finally:
        _local_free(result_blob.pbData)


def _unprotect(data: bytes) -> bytes:
    if os.name != "nt":
        raise JwciCredentialError("自动读取教务密码目前只支持 Windows 本机加密")
    source = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source_blob = _Blob(len(data), source)
    result_blob = _Blob()
    description = wintypes.LPWSTR()
    if not _crypt_unprotect(
        ctypes.byref(source_blob),
        ctypes.byref(description),
        None,
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(result_blob),
    ):
        raise JwciCredentialError("教务密码读取失败，可能已由其他 Windows 用户保存")
    try:
        return ctypes.string_at(result_blob.pbData, result_blob.cbData)
    finally:
        if description:
            _local_free(description)
        _local_free(result_blob.pbData)


def save_credentials(username: str, password: str, path: str | Path) -> None:
    """Encrypt and atomically save credentials for the current Windows user."""
    username = str(username).strip()
    password = str(password)
    if not username or not password:
        raise JwciCredentialError("账号和密码不能为空")
    payload = (username + "\n" + password).encode("utf-8")
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_bytes(_protect(payload))
    os.replace(temporary, destination)


def load_credentials(path: str | Path) -> tuple[str, str]:
    """Load credentials for the current Windows user without exposing them in JSON."""
    try:
        raw = Path(path).read_bytes()
    except FileNotFoundError as exc:
        raise JwciCredentialError("尚未保存教务账号密码") from exc
    except OSError as exc:
        raise JwciCredentialError(f"读取教务账号密码失败: {exc}") from exc
    try:
        username, password = _unprotect(raw).decode("utf-8").split("\n", 1)
    except (UnicodeDecodeError, ValueError) as exc:
        raise JwciCredentialError("教务账号密码文件损坏") from exc
    if not username or not password:
        raise JwciCredentialError("教务账号密码文件为空")
    return username, password


def credentials_exist(path: str | Path) -> bool:
    return Path(path).is_file()


def delete_credentials(path: str | Path) -> None:
    try:
        Path(path).unlink()
    except FileNotFoundError:
        return
