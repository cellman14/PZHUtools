"""HTML 解码、正文/附件/图片/PDF 提取的共享工具。

两个站点都是 Visual SiteBuilder 页面，正文容器基本一致；差异留给各自的
列表/元数据解析器，这里只处理与站点无关的 HTML 内容。
"""
from __future__ import annotations

import re
from urllib.parse import unquote, urljoin, urlparse

from bs4 import BeautifulSoup, NavigableString, Tag

FILE_EXTENSIONS = frozenset({
    "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
    "zip", "rar", "7z", "txt", "csv",
})
IMAGE_EXTENSIONS = frozenset({"jpg", "jpeg", "png", "gif", "bmp", "webp", "svg"})

CONTENT_SELECTORS = (
    "#vsb_content",
    ".v_news_content",
    ".article-p",
    "div[class*=contentstyle]",
)


class PzhuParseError(RuntimeError):
    """页面结构与预期不符，或拿到了站点的 404/错误页。"""


def decode_html(raw: bytes) -> str:
    """站点均为 UTF-8（部分带 BOM）；GB18030 仅作兜底。"""
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        bad = text.count("\ufffd")
        if bad <= max(2, len(text) // 2000):
            return text
    return raw.decode("utf-8", errors="replace")


def make_soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def clean_inline(text: str) -> str:
    text = (
        str(text or "")
        .replace("\u200b", "")
        .replace("\ufeff", "")
        .replace("\xa0", " ")
        .replace("\u3000", " ")
    )
    return re.sub(r"\s+", " ", text).strip()


def normalize_text(text: str) -> str:
    text = (
        str(text or "")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\u200b", "")
        .replace("\ufeff", "")
        .replace("\xa0", " ")
        .replace("\u3000", " ")
    )
    lines: list[str] = []
    blank = 0
    for line in text.split("\n"):
        line = re.sub(r"[ \t]+", " ", line).strip()
        if line:
            lines.append(line)
            blank = 0
        else:
            blank += 1
            if blank <= 1:
                lines.append("")
    return "\n".join(lines).strip()


# 正文换行只认块级标签与 <br>：内联 span 里的数字/词不应被拆成单独一行。
_BLOCK_TAGS = frozenset({
    "p", "div", "br", "li", "ul", "ol", "tr", "td", "th", "table",
    "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "section", "article",
})


def text_of_node(node) -> str:
    """把正文容器转成保留段落结构的纯文本。"""
    parts: list[str] = []
    for child in node.descendants:
        if isinstance(child, NavigableString):
            parts.append(str(child))
        elif isinstance(child, Tag) and child.name in _BLOCK_TAGS:
            parts.append("\n")
    return normalize_text("".join(parts))


def extension_of(url: str) -> str:
    path = urlparse(str(url or "")).path
    name = path.rsplit("/", 1)[-1]
    if "." not in name:
        return ""
    ext = name.rsplit(".", 1)[-1].lower()
    return ext if re.fullmatch(r"[a-z0-9]{1,8}", ext) else ""


def filename_of(url: str) -> str:
    path = urlparse(str(url or "")).path
    return unquote(path.rsplit("/", 1)[-1]) or "附件"


def is_attachment_url(url: str) -> bool:
    low = str(url or "").lower()
    if "download.jsp" in low:
        return True
    ext = extension_of(low)
    return ext in FILE_EXTENSIONS


def extract_pdf_url(html: str, base_url: str) -> str:
    patterns = (
        r"""showVsbpdfIframe\(\s*["']([^"']+?\.pdf(?:\?[^"']*)?)["']""",
        r"""<iframe[^>]+src=["']([^"']+?\.pdf[^"']*)["']""",
    )
    for pattern in patterns:
        match = re.search(pattern, html or "", re.IGNORECASE)
        if match:
            return urljoin(base_url, match.group(1).strip())
    return ""


def find_content_node(soup: BeautifulSoup):
    for selector in CONTENT_SELECTORS:
        node = soup.select_one(selector)
        if node is not None:
            return node
    return None


def _clean_attachment_name(text: str, url: str) -> str:
    name = clean_inline(text)
    name = re.sub(r"^附件\s*[：:]\s*", "", name)
    name = re.sub(r"^下载此?\s*", "", name)
    if not name or name in {"下载", "附件"}:
        fallback = filename_of(url)
        name = "" if fallback.lower().startswith("download.jsp") else fallback
    return name or "附件"


def _attachment_ext(text: str, url: str) -> str:
    """download.jsp 的路径扩展名没有意义，真实类型看链接文字。"""
    if filename_of(url).lower().startswith("download.jsp"):
        return extension_of(text)
    return extension_of(url) or extension_of(text)


_PLACEHOLDER_TEXT = {
    "下载此PDF文件", "下载PDF文件", "PDF文件", "下载此文件", "下载附件", "附件",
}

_PDF_FALLBACK_PREFIX_RE = re.compile(
    r"如果您无法在线浏览此\s*PDF\s*文件\s*[，,]\s*则(?:可以|可)?\s*"
)

_PDF_DOWNLOAD_LINK_RE = re.compile(r"下载此\s*PDF\s*文件")

_PDF_FALLBACK_RE = re.compile(
    r"如果您无法在线浏览此\s*PDF\s*文件\s*[，,]\s*则(?:可以|可)?\s*"
    r"(?:"
        r"(?:下载免费小巧的\s*)?福昕\s*[（(]?\s*Foxit\s*[)）]?\s*PDF\s*阅读器\s*[,，]?\s*"
        r"安装后即可\u5728\u7ebf(?:\u9605\u8bfb|\u9605\u89c8|\u6d4f\u89c8)\s*或\s*"
    r")?"
    r"(?:"
        r"(?:下载免费的\s*)?Adobe\s*Reader\s*PDF\s*阅读器\s*[,，]?\s*"
        r"安装后即可\u5728\u7ebf(?:\u9605\u8bfb|\u9605\u89c8|\u6d4f\u89c8)\s*或\s*"
    r")?"
    r"下载此\s*PDF\s*文件",
    re.IGNORECASE,
)

_PDF_FALLBACK_TAIL_RE = re.compile(
    r"(?:下载免费小巧的\s*)?福昕\s*[（(]?\s*Foxit\s*[)）]?\s*PDF\s*阅读器\s*[,，]?\s*"
    r"安装后即可\u5728\u7ebf(?:\u9605\u8bfb|\u9605\u89c8|\u6d4f\u89c8)\s*或\s*"
    r"(?:下载免费的\s*)?Adobe\s*Reader\s*PDF\s*阅读器\s*[,，]?\s*"
    r"安装后即可\u5728\u7ebf(?:\u9605\u8bfb|\u9605\u89c8|\u6d4f\u89c8)\s*或\s*"
    r"下载此\s*PDF\s*文件",
    re.IGNORECASE,
)


def _is_placeholder_text(text: str) -> bool:
    return re.sub(r"\s+", "", str(text or "")) in _PLACEHOLDER_TEXT


def _is_pdf_placeholder(text: str, pdf_url: str) -> bool:
    compact = re.sub(r"\s+", "", str(text or ""))
    if _is_placeholder_text(compact):
        return True
    return bool(pdf_url) and bool(re.fullmatch(r"\d{1,4}", compact))


def _strip_pdf_fallback(text: str) -> str:
    """移除 CMS 为内嵌 PDF 注入的阅读器下载提示，保留其后的真实文字。"""
    if not (
        _PDF_FALLBACK_PREFIX_RE.search(text or "")
        or _PDF_DOWNLOAD_LINK_RE.search(text or "")
        or _PDF_FALLBACK_RE.search(text or "")
        or _PDF_FALLBACK_TAIL_RE.search(text or "")
    ):
        return text
    cleaned = text
    while True:
        updated = _PDF_FALLBACK_PREFIX_RE.sub("", cleaned)
        updated = _PDF_FALLBACK_RE.sub("", updated)
        updated = _PDF_FALLBACK_TAIL_RE.sub("", updated)
        updated = _PDF_DOWNLOAD_LINK_RE.sub("", updated)
        if updated == cleaned:
            break
        cleaned = updated
    return normalize_text(cleaned)


def _is_icon_image(url: str) -> bool:
    low = str(url or "").lower()
    return "/filetypeimages/" in low or "/images/icon_" in low


def _collect_images(node) -> list[str]:
    images: list[str] = []
    for img in node.find_all("img"):
        for name in ("data-src", "orisrc", "src"):
            src = str(img.get(name) or "").strip()
            if not src or src.startswith("data:"):
                continue
            images.append(src)
    return images


def extract_content_from_soup(soup: BeautifulSoup, base_url: str) -> dict:
    content = find_content_node(soup)
    raw_html = str(soup)
    pdf_url = extract_pdf_url(raw_html, base_url)

    images: list[str] = []
    attachments: list[dict[str, str]] = []
    seen_images: set[str] = set()
    seen_attachments: set[str] = set()

    def add_image(url: str) -> None:
        key = url.split("#", 1)[0]
        if _is_icon_image(url) or key in seen_images:
            return
        seen_images.add(key)
        images.append(url)

    def add_attachment(href: str, text: str) -> None:
        url = urljoin(base_url, href.strip())
        if not is_attachment_url(url):
            return
        ext = _attachment_ext(text, url)
        if ext in IMAGE_EXTENSIONS:
            add_image(url)
            return
        key = url.split("#", 1)[0]
        if key in seen_attachments:
            return
        seen_attachments.add(key)
        attachments.append({
            "name": _clean_attachment_name(text, url),
            "url": url,
            "ext": ext,
        })

    scopes = []
    if content is not None:
        scopes.append(content)
    article = soup.select_one(".article-p")
    if article is not None and article is not content:
        scopes.append(article)
    for attach in soup.select("span[class*=attachfont]"):
        scopes.append(attach)

    for scope in scopes:
        for href, text in _anchors(scope):
            add_attachment(href, text)
        for src in _collect_images(scope):
            add_image(urljoin(base_url, src))

    if pdf_url:
        pdf_key = pdf_url.split("#", 1)[0]
        attachments = [
            a for a in attachments if a["url"].split("#", 1)[0] != pdf_key
        ]

    text = ""
    if content is not None:
        for tag in content.find_all(["script", "style", "noscript", "iframe"]):
            tag.decompose()
        text = _strip_pdf_fallback(text_of_node(content))
        if _is_pdf_placeholder(text, pdf_url):
            text = ""

    if text:
        status = "ok"
    elif pdf_url:
        status = "pdf_only"
    elif attachments:
        status = "attachment_only"
    else:
        status = "empty"

    return {
        "content_text": text,
        "images": images,
        "attachments": attachments,
        "pdf_url": pdf_url,
        "status": status,
    }


def extract_content(html: str, base_url: str) -> dict:
    return extract_content_from_soup(make_soup(html), base_url)


def _anchors(scope):
    for anchor in scope.find_all("a", href=True):
        yield anchor["href"], anchor.get_text(" ", strip=True)


def looks_like_error_page(html: str) -> bool:
    head = (html or "")[:4000]
    return bool(re.search(r"404|错误提示|页面未找到|not found", head, re.IGNORECASE))
