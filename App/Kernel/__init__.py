"""跨插件共享内核：配置、网络、异常与通用工具。

依赖方向：Core 不 import Accounts/Data/Plugin；其余模块只能依赖 Core 的公开面。
"""
