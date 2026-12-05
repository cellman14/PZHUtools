"""news 插件装配：归档、抓取客户端与后台刷新线程。"""
from __future__ import annotations

from Plugin.base import Plugin

from .NewsRefresher import NewsRefresher
from .NewsStore import NewsStore
from .PzhuNewsImport import channel_specs, crawl, make_client


class NewsPlugin(Plugin):
    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.store = NewsStore(ctx.storage_dir)
        self.client = make_client()
        self.refresher = NewsRefresher(
            self.store,
            channel_specs,
            lambda key, known_ids, max_pages: crawl(
                self.client, key, known_ids=known_ids, max_pages=max_pages
            ),
            interval_sec=ctx.config.NEWS_REFRESH_SEC,
            max_pages=2,
        )

    def start(self) -> None:
        self.refresher.start()

    def stop(self) -> None:
        self.refresher.stop()

    def blueprint(self):
        from .routes import build_blueprint

        return build_blueprint(self)


def create_plugin(ctx) -> NewsPlugin:
    return NewsPlugin(ctx)
