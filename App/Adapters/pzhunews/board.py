"""攀枝花学院公告栏 board.pzhu.cn。

列表：?PAGENUM=N（35 条/页），日期只有 MM/DD，年份以详情页为准。
详情：content.jsp?...&wbnewsid=...，正文在 #vsb_content；部分公告正文是
嵌入 PDF（showVsbpdfIframe），附件链接在 span.attachfont。
"""
from __future__ import annotations

import math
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
from .pzhu_time import parse_board_list_date, parse_detail_date

SITE = "board.pzhu.cn"
CHANNEL = "board"
LABEL = "公告栏"
BASE = "https://board.pzhu.cn"
PAGE_SIZE = 35


def list_url(page: int, total_pages: int | None = None) -> str:
    if total_pages:
        return f"{BASE}/?totalpage={int(total_pages)}&PAGENUM={int(page)}"
    return f"{BASE}/?PAGENUM={int(page)}"


def fetch_list_page(client, page: int, total_pages: int | None = None):
    url = list_url(page, total_pages)
    html = client.get_text(url)
    return parse_list(html, page, url)


def fetch_detail(client, row: dict) -> dict:
    url = row["url"]
    referer = row.get("list_url") or f"{BASE}/"
    html = client.get_text(url, referer=referer)
    return parse_detail(html, url)


def parse_total_pages(html: str) -> int:
    matches = [int(x) for x in re.findall(r"totalpage=(\d+)", html or "")]
    if matches:
        return max(1, max(matches))
    match = re.search(r"共\s*(\d+)\s*条", html or "")
    if match:
        return max(1, math.ceil(int(match.group(1)) / PAGE_SIZE))
    return 1


def parse_list(html: str, page: int, page_url_value: str) -> tuple[list[dict], int]:
    if looks_like_error_page(html) and "wbnewsid=" not in (html or ""):
        raise PzhuParseError("公告栏列表返回错误页")
    soup = make_soup(html)
    total_pages = parse_total_pages(html)
    rows: list[dict] = []
    seen: set[str] = set()

    for tr in soup.find_all("tr"):
        anchors = [a for a in tr.find_all("a", href=True) if "wbnewsid=" in a["href"]]
        if not anchors:
            continue
        target = anchors[0]
        match = re.search(r"wbnewsid=(\d+)", target["href"])
        if not match:
            continue
        native_id = match.group(1)
        if native_id in seen:
            continue
        seen.add(native_id)

        title = ""
        for anchor in anchors:
            if anchor.get("title"):
                title = clean_inline(anchor["title"])
                break
        if not title:
            title = clean_inline(target.get_text(" ", strip=True))

        department = ""
        department_el = tr.select_one("span[class*=columnstyle]")
        if department_el is not None:
            department = clean_inline(department_el.get_text(" ", strip=True))
            department = re.sub(r"^\[(.*)\]$", r"\1", department).strip()

        raw_date = ""
        date_el = tr.select_one("span[class*=timestyle]")
        if date_el is not None:
            raw_date = clean_inline(date_el.get_text(" ", strip=True))
        published_at, estimated = parse_board_list_date(raw_date)

        rows.append({
            "site": SITE,
            "channel": CHANNEL,
            "native_id": native_id,
            "title": title,
            "url": urljoin(page_url_value, target["href"]),
            "department": department,
            "summary": "",
            "published_at": published_at,
            "date_estimated": estimated,
            "list_date": raw_date,
            "list_page": page,
            "list_url": page_url_value,
        })

    if not rows:
        raise PzhuParseError(f"公告栏第 {page} 页未解析到条目")
    return rows, total_pages


def parse_detail(html: str, url: str) -> dict:
    soup = make_soup(html)
    if looks_like_error_page(html) and find_content_node(soup) is None:
        raise PzhuParseError(f"公告栏详情返回错误页：{url}")

    title = ""
    title_el = soup.select_one("td[class*=titlestyle]")
    if title_el is not None:
        title = clean_inline(title_el.get_text(" ", strip=True))
    if not title:
        title_tag = soup.find("title")
        if title_tag is not None:
            title = clean_inline(title_tag.get_text(" ", strip=True))
            title = re.sub(r"\s*-\s*攀枝花学院公告栏\s*$", "", title)

    published_at = ""
    date_el = soup.select_one("span[class*=timestyle]")
    if date_el is not None:
        published_at = parse_detail_date(date_el.get_text(" ", strip=True))

    author = ""
    author_el = soup.select_one("span[class*=authorstyle]")
    if author_el is not None:
        author = clean_inline(author_el.get_text(" ", strip=True))

    content = extract_content_from_soup(soup, url)
    return {
        "title": title,
        "published_at": published_at,
        "source": author,
        "content_text": content["content_text"],
        "images": content["images"],
        "attachments": content["attachments"],
        "pdf_url": content["pdf_url"],
        "status": content["status"],
    }
