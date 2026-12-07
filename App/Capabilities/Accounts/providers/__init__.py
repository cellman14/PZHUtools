"""账号来源 provider：学习通、教务、企业微信/智行。"""

from Capabilities.Accounts.providers.base import AccountProvider
from Capabilities.Accounts.providers.academic import AcademicProvider
from Capabilities.Accounts.providers.wecom import WecomProvider
from Capabilities.Accounts.providers.xuexitong import XuexitongProvider

__all__ = [
    "AccountProvider",
    "AcademicProvider",
    "WecomProvider",
    "XuexitongProvider",
]
