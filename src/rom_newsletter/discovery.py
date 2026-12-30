"""Bounded alternatives to vendor-specific listing markup."""

import json
import re
import xml.etree.ElementTree as ET
from html import unescape
from urllib.parse import urljoin, urlparse

from rom_newsletter.page_dates import parse_datetime_string
from rom_newsletter.rss_client import _hit_from_rss_item, _rss_items

# Only follow known article paths. Sitemap lastmod helps prioritize retrieval,
# but never substitutes for an article's publication date.
SITEMAPS = {
    "luminary": ("/sitemap.xml", r"/resources/[^/]+/?"),
    "vinci4d": ("/post-sitemap.xml", r"/(?:blog|news)/[^/]+/?"),
    "akselos": ("/post-sitemap.xml", r"/[^/]+/?"),
}


def trusted(url, base):
    try:
        parsed = urlparse(url)
        return parsed.scheme == "https" and parsed.netloc == urlparse(base).netloc
    except ValueError:
        return False


def sitemap_rows(xml, base, path_pattern):
    rows = {}
    for node in ET.fromstring(xml).findall("{*}url"):
        url = (node.findtext("{*}loc") or "").strip()
        if trusted(url, base) and re.fullmatch(path_pattern, urlparse(url).path):
            rows[url] = node.findtext("{*}lastmod") or ""
    urls = sorted(reversed(rows), key=rows.get, reverse=True)[:20]
    return [(url, urlparse(url).path.rstrip("/").split("/")[-1].replace("-", " "), None) for url in urls]


def feed_rows(xml, base):
    rows = []
    for item in _rss_items(ET.fromstring(xml)):
        hit, date = _hit_from_rss_item(item, base, source_category="industry")
        if hit and date and trusted(hit.url, base):
            rows.append((hit.url, hit.title, date))
    return rows


def structured_rows(html, base):
    rows = {}
    for raw in re.findall(r"""<script[^>]*type=["']application/ld\+json["'][^>]*>(.*?)</script>""", html, re.I | re.S):
        try:
            stack = [json.loads(raw)]
        except (ValueError, RecursionError):
            continue
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            if not isinstance(node, dict):
                continue
            stack.extend(node.values())
            if node.get("@type") not in ("Article", "NewsArticle", "BlogPosting"):
                continue
            link = node.get("url")
            title = node.get("headline") or node.get("name")
            if not isinstance(link, str) or not link or not isinstance(title, str):
                continue
            try:
                url = urljoin(base, link)
            except ValueError:
                continue
            if trusted(url, base) or (
                urlparse(base).hostname == "luminary.ai"
                and url.startswith(("https://www.globenewswire.com/", "https://www.prnewswire.com/"))
            ):
                date = parse_datetime_string(str(node.get("datePublished", "")))
                rows[url] = (url, unescape(title), date)
    return list(reversed(rows.values()))


def article_links(html, base, key):
    """Recover links even when the publisher removes card classes or date fields."""
    prefix = "/resources/" if key == "physicsx" else "/news/"
    urls = {}
    for attr, value in re.findall(r"""\b(href|data-slug)=["']([^"']+)["']""", html, re.I):
        if attr.lower() == "data-slug":
            if key != "physicsx":
                continue
            value = prefix + value
        if value.startswith(urljoin(base, prefix)):
            value = urlparse(value).path
        if re.fullmatch(prefix + r"[\w-]+/?", value):
            url = urljoin(base, value)
            urls[url] = (url, value.strip("/").split("/")[-1].replace("-", " "), None)
    return list(urls.values())[:20]
