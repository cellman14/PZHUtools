"""攀枝花学院官网新闻：攀大要闻（pdyw）与通知公告（tzgg）。

列表分页是倒序编号：第 1 页是最新，第 2 页 URL 是 /{total-1}.htm，
最后一页是 /1.htm。列表项含标题、日期、摘要；详情正文在 #vsb_content。
"""
from __future__ import annotations

import re
from urllib.parse import urljoin

from .html_content import (
    PzhuParseError,
    clean_inline,
    extract_content_from_soup,
    find_content_node,
    looks_like_error_page,
    make_soup,
)
from .pzhu_time import parse_detail_date, parse_news_list_date

SITE = "www.pzhu.cn"
CHANNELS: dict[str, dict[str, str]] = {
    "pdyw": {
        "label": "攀大要闻",
        "list_url": "https://www.pzhu.cn/index/pdyw.htm",
        "dir": "index",
        "name": "pdyw",
    },
    "tzgg": {
        "label": "通知公告",
        "list_url": "https://www.pzhu.cn/xngg/tzgg.htm",
        "dir": "xngg",
        "name": "tzgg",
    },
}


def channel_spec(channel: str) -> dict[str, str]:
    try:
        return CHANNELS[channel]
    except KeyError as exc:
        raise ValueError(f"未知官网频道：{channel}") from exc


def list_url(channel: str, page: int, total_pages: int | None = None) -> str:
    spec = channel_spec(channel)
    if page <= 1 or not total_pages:
        return spec["list_url"]
    reversed_page = int(total_pages) + 1 - int(page)
    if reversed_page < 1:
        return spec["list_url"]
    return f"https://www.pzhu.cn/{spec['dir']}/{spec['name']}/{reversed_page}.htm"


def fetch_list_page(client, channel: str, page: int, total_pages: int | None = None):
    url = list_url(channel, page, total_pages)
    html = client.get_text(url)
    return parse_list(html, channel, page, url)


def fetch_detail(client, row: dict) -> dict:
    url = row["url"]
    referer = row.get("list_url") or "https://www.pzhu.cn/"
    html = client.get_text(url, referer=referer)
    return parse_detail(html, url)


def parse_total_pages(html: str) -> int:
    match = re.search(r"_simple_list_gotopage_fun\((\d+)", html or "")
    if match:
        return max(1, int(match.group(1)))
    match = re.search(r'id="u14_goto"[^>]*?(\d+)', html or "")
    if match:
        return max(1, int(match.group(1)))
    return 1


def parse_list(html: str, channel: str, page: int, page_url_value: str) -> tuple[list[dict], int]:
    spec = channel_spec(channel)
    if looks_like_error_page(html) and "/info/" not in (html or ""):
        raise PzhuParseError(f"官网 {channel} 列表返回错误页")
    soup = make_soup(html)
    total_pages = parse_total_pages(html)
    rows: list[dict] = []
    seen: set[str] = set()

    for item in soup.select("ul.xw-list li"):
        anchor = item.find("a", href=True)
        if anchor is None or "/info/" not in anchor["href"]:
            continue
        match = re.search(r"/info/([^/]+)/(\d+)\.htm", anchor["href"])
        if not match:
            continue
        native_id = f"{match.group(1)}/{match.group(2)}"
        if native_id in seen:
            continue
        seen.add(native_id)

        title = clean_inline(anchor.get("title") or "")
        if not title:
            title_el = item.select_one(".xw-list-tt")
            if title_el is not None:
                title = clean_inline(title_el.get_text(" ", strip=True))

        published_at = ""
        date_el = item.select_one(".tz-date")
        if date_el is not None:
            published_at = parse_news_list_date(date_el.get_text(" ", strip=True))

        summary = ""
        summary_el = item.select_one(".xw-list-p")
        if summary_el is not None:
            summary = clean_inline(summary_el.get_text(" ", strip=True))

        rows.append({
            "site": SITE,
            "channel": channel,
            "native_id": native_id,
            "title": title,
            "url": urljoin(page_url_value, anchor["href"]),
            "department": "",
            "summary": summary,
            "published_at": published_at,
            "date_estimated": False,
            "list_date": published_at,
            "list_page": page,
            "list_url": page_url_value,
            "label": spec["label"],
        })

    if not rows:
        raise PzhuParseError(f"官网 {channel} 第 {page} 页未解析到条目")
    return rows, total_pages


def parse_detail(html: str, url: str) -> dict:
    soup = make_soup(html)
    if looks_like_error_page(html) and find_content_node(soup) is None:
        raise PzhuParseError(f"官网详情返回错误页：{url}")

    title = ""
    for selector in ("h1.article-tt", "h2.article-tt2"):
        title_el = soup.select_one(selector)
        if title_el is not None:
            candidate = clean_inline(title_el.get_text(" ", strip=True))
            if candidate:
                title = candidate
                break
    if not title:
        title_tag = soup.find("title")
        if title_tag is not None:
            title = clean_inline(title_tag.get_text(" ", strip=True))
            title = re.sub(r"\s*-\s*攀枝花学院官网\s*$", "", title)

    meta_text = ""
    meta_el = soup.select_one(".article-sm")
    if meta_el is not None:
        meta_text = clean_inline(meta_el.get_text(" ", strip=True))

    published_at = parse_detail_date(meta_text)
    source = ""
    author = ""
    match = re.search(r"来源\s*[：:]\s*(.*?)\s*作者\s*[：:]\s*(.*?)(?:\s*点击数|\s*$)", meta_text)
    if match:
        source = clean_inline(match.group(1))
        author = clean_inline(match.group(2))
    else:
        match = re.search(r"来源\s*[：:]\s*(.*?)(?:\s*点击数|\s*$)", meta_text)
        if match:
            source = clean_inline(match.group(1))

    content = extract_content_from_soup(soup, url)
    return {
        "title": title,
        "published_at": published_at,
        "source": source,
        "author": author,
        "content_text": content["content_text"],
        "images": content["images"],
        "attachments": content["attachments"],
        "pdf_url": content["pdf_url"],
        "status": content["status"],
    }
