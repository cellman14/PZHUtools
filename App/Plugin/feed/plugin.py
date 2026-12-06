"""Feed 插件装配：存档、事件、注册表、拉取线程与路由。

运行数据全部落在 ``ctx.storage_dir``（默认 App/Plugin/feed/storage/）：
- ``<channel>_<kind>_YYYY-MM.json`` 条目分月存档（可重建）
- ``events_YYYY-MM.json`` 检测事件
- ``sources_state.json`` 源健康态
- ``sources_config.json`` 可选覆盖：poll_interval / retention_months
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from Plugin.base import Plugin

from .FeedEventLog import FeedEventLog
from .FeedPoller import FeedPoller
from .FeedSourceRegistry import MODE_PULL, FeedSourceRegistry
from .FeedStore import FeedStore
from .sources import ChaoxingInbox, ChaoxingTodo

CONFIG_NAME = "sources_config.json"


class FeedPlugin(Plugin):
    label = "待办与消息聚合"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        config = ctx.config
        storage = ctx.storage_dir
        self.store = FeedStore(storage, flush_interval=config.FEED_FLUSH_INTERVAL)
        self.events = FeedEventLog(storage)
        self.registry = FeedSourceRegistry(storage / "sources_state.json")
        self.poller = FeedPoller(
            self.registry,
            self.store,
            self.events,
            retention_provider=lambda: int(self._config().get("retention_months") or 0),
            trash_dir=storage / "trash",
        )
        self._register_sources()
        self._login_listener = self._on_login

    # ── 配置与源注册 ──────────────────────────────────────────────
    def _config(self) -> dict:
        """sources_config.json 坏/缺按默认。"""
        try:
            payload = json.loads(
                (self.ctx.storage_dir / CONFIG_NAME).read_text(encoding="utf-8")
            )
            return payload if isinstance(payload, dict) else {}
        except (OSError, ValueError):
            return {}

    def retention_months(self) -> int:
        return int(self._config().get("retention_months") or 0)

    def _register_sources(self) -> None:
        overrides = self._config().get("poll_interval") or {}

        def interval(key: str, default: int) -> int:
            try:
                return int(overrides.get(key) or default)
            except (TypeError, ValueError):
                return default

        config = self.ctx.config
        xuexitong = self.ctx.data.xuexitong
        self.registry.register(ChaoxingInbox.make_source(
            xuexitong,
            poll_interval_sec=interval("chaoxing:message", config.INBOX_POLL_SEC),
        ))
        self.registry.register(ChaoxingTodo.make_source(
            xuexitong,
            poll_interval_sec=interval("chaoxing:todo", config.TODO_POLL_SEC),
        ))

    # ── 生命周期 ──────────────────────────────────────────────────
    def start(self) -> None:
        self.ctx.accounts.add_login_listener(self._login_listener)
        self.poller.start()

    def stop(self) -> None:
        self.poller.stop()
        self.store.flush()
        self.ctx.accounts.remove_login_listener(self._login_listener)

    def _on_login(self, source: str, result: dict) -> None:
        """学习通登录成功 → 重置拉取退避，让自动拉取立即恢复。"""
        if source != "xuexitong":
            return
        now = time.time()
        for spec in self.registry.list_specs():
            if spec.mode == MODE_PULL:
                self.registry.mark_success(spec.key, now - spec.poll_interval_sec)

    # ── 路由 ──────────────────────────────────────────────────────
    def blueprint(self):
        from .routes import build_blueprint

        return build_blueprint(self)


def create_plugin(ctx) -> FeedPlugin:
    return FeedPlugin(ctx)
