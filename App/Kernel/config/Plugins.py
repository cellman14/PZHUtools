"""插件启停清单（ConfigFile）。

卸载或临时停用插件时，把它的 key 加进 DISABLED_PLUGINS 即可；
加载器只看这份清单，不需要修改发现逻辑或 Main.py。
"""
from __future__ import annotations

DISABLED_PLUGINS: frozenset[str] = frozenset()
