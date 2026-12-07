"""Windows DPAPI 加解密（从 Adapters/jwci/credentials.py 迁入，语义不变）。"""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes


class DpapiError(RuntimeError):
    """本机凭据密文无法加密或解密。"""


if os.name == "nt":
    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

    _CRYPTPROTECT_UI_FORBIDDEN = 0x1
    # 用私有 WinDLL 句柄：ctypes.windll 会缓存函数对象，argtypes 与其它
    # DPAPI 实现（如旧 jwci.credentials）共享时互相覆盖。
    _crypt32 = ctypes.WinDLL("crypt32")
    _kernel32 = ctypes.WinDLL("kernel32")
    _crypt_protect = _crypt32.CryptProtectData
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
    _crypt_unprotect = _crypt32.CryptUnprotectData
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
    _local_free = _kernel32.LocalFree
    _local_free.argtypes = [wintypes.HLOCAL]
    _local_free.restype = wintypes.HLOCAL


def protect(data: bytes) -> bytes:
    if os.name != "nt":
        raise DpapiError("自动保存教务密码目前只支持 Windows 本机加密")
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
        raise DpapiError("Windows 无法加密教务密码")
    try:
        return ctypes.string_at(result_blob.pbData, result_blob.cbData)
    finally:
        _local_free(result_blob.pbData)


def unprotect(data: bytes) -> bytes:
    if os.name != "nt":
        raise DpapiError("自动读取教务密码目前只支持 Windows 本机加密")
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
        raise DpapiError("教务密码读取失败，可能已由其他 Windows 用户保存")
    try:
        return ctypes.string_at(result_blob.pbData, result_blob.cbData)
    finally:
        if description:
            _local_free(description)
        _local_free(result_blob.pbData)
