"""故障计数：连续失败达到阈值后由 Runtime 停用工具。

设计约定（模块划分 4.3 / 4.7）：任务连续失败 5 次 → 工具 ``failed``，任务停止。
计数是「连续」的：任何一次成功都会清零。计数器线程安全，供 P1.3 的任务线程
与 P0.6 的动作线程共用。
"""
from __future__ import annotations

import threading

#: 连续失败多少次后自动停用。
DEFAULT_FAULT_THRESHOLD = 5


class FaultTracker:
    """按工具累计连续失败次数；成功一次清零。"""

    def __init__(self, threshold: int = DEFAULT_FAULT_THRESHOLD) -> None:
        if not isinstance(threshold, int) or isinstance(threshold, bool) or threshold < 1:
            raise ValueError("threshold 必须是正整数")
        self._threshold = threshold
        self._counts: dict[str, int] = {}
        self._lock = threading.Lock()

    @property
    def threshold(self) -> int:
        """达到多少次连续失败触发停用。"""
        return self._threshold

    def record_failure(self, tool_id: str) -> int:
        """记录一次失败，返回该工具当前连续失败次数。"""
        with self._lock:
            count = self._counts.get(tool_id, 0) + 1
            self._counts[tool_id] = count
            return count

    def record_success(self, tool_id: str) -> None:
        """记录一次成功，清零该工具的连续失败次数。"""
        with self._lock:
            self._counts.pop(tool_id, None)

    def consecutive(self, tool_id: str) -> int:
        """当前连续失败次数；没有记录时为 0。"""
        with self._lock:
            return self._counts.get(tool_id, 0)

    def reset(self, tool_id: str) -> None:
        """清除单个工具的计数（停用、重新加载时调用）。"""
        with self._lock:
            self._counts.pop(tool_id, None)

    def clear(self) -> None:
        """清除全部计数（运行时整体重载时调用）。"""
        with self._lock:
            self._counts.clear()


__all__ = ["DEFAULT_FAULT_THRESHOLD", "FaultTracker"]
