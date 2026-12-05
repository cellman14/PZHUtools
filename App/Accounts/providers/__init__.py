"""账号来源 provider：学习通、教务、企业微信/智行。"""

from Accounts.providers.base import AccountProvider
from Accounts.providers.academic import AcademicProvider
from Accounts.providers.wecom import WecomProvider
from Accounts.providers.xuexitong import XuexitongProvider

__all__ = [
    "AccountProvider",
    "AcademicProvider",
    "WecomProvider",
    "XuexitongProvider",
]
