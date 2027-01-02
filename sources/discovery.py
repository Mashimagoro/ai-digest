"""从精选和研究结果中发现原文，只导入标题、链接和来源信息。"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import requests

from sources.feeds import _clean_title


def _article(title, url, published, source: str) -> dict | None:
    if not all(isinstance(s, str) and s.strip() for s in (title, url, published)):
        return None
    # 只取文章标题，避免把长帖、内嵌标记或带凭据的地址带入邮件。
    title = _clean_title(title)
    if not title or len(title) > 240 or re.search(r"[<>]|\]\(", title + source):
        return None
    if re.search(r'[\s<>"\\()]', url):
        return None
    try:
        link = urlsplit(url)
        dt = datetime.fromisoformat(published.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            # Last30Days 也允许仅提供日期，按 UTC 日初保守处理。
            if len(published) != 10:
                return None
            dt = dt.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None
    if link.scheme not in ("http", "https") or not link.hostname or link.username is not None:
        return None
    if link.hostname in {"twitter.com", "x.com"} or link.hostname.endswith((".twitter.com", ".x.com")):
        return None
    if dt > datetime.now(timezone.utc):
        return None
    return {
        "id": url, "url": url, "title": title, "source": source,
        "published": dt.isoformat(), "_published_dt": dt, "summary": "", "title_only": True,
    }


def fetch_aihot() -> list[dict]:
    """每天只读一次精选首屏。接口只有 24h / 7d，交给主流程收窄到本地窗口。"""
    try:
        response = requests.get(
            "https://aihot.news/api/v1/items",
            params={"mode": "selected", "window": "7d", "limit": 12},
            headers={"User-Agent": "ai-digest/1.0", "Accept-Encoding": "gzip"},
            allow_redirects=False,
            timeout=15,
        )
        response.raise_for_status()
        if response.status_code != 200:
            return []
        data = response.json()
    except requests.RequestException as exc:
        print(f"  [AIHOT] FAILED: {exc}")
        return []
    if (
        not isinstance(data, dict)
        or data.get("schemaVersion") != 1
        or not isinstance(data.get("items"), list)
    ):
        print("  [AIHOT] 非预期的 v1 响应，跳过")
        return []

    items = []
    for row in data["items"]:
        if not isinstance(row, dict) or row.get("selected") is not True:
            continue
        links, source = row.get("links"), row.get("source")
        if not isinstance(links, dict) or not isinstance(source, dict):
            continue
        name, canonical = source.get("name"), links.get("aihot")
        if not isinstance(name, str) or not name.strip():
            continue
        if not isinstance(canonical, str) or not re.fullmatch(r"https://aihot\.news/items/[\w-]+", canonical):
            continue
        credit = row.get("attribution")
        if credit is not None and (
            not isinstance(credit, dict) or credit.get("name") != "AIHOT" or credit.get("url") != canonical
        ):
            continue
        item = _article(
            row.get("originalTitle"), links.get("original"), row.get("publishedAt"),
            f"{' '.join(name.split())} · AIHOT",
        )
        if item:
            item["source_url"] = canonical
            items.append(item)
    return sorted(items, key=lambda item: item["_published_dt"], reverse=True)


def load_last30days() -> list[dict]:
    """仅消费经许可的本地 agent JSON，不调用外部搜索、读取登录态或导入正文。"""
    path = os.getenv("LAST30DAYS_EXPORT")
    if not path:
        print("  [Last30Days] 未指定 LAST30DAYS_EXPORT，跳过")
        return []
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"  [Last30Days] 无法读取导出：{type(exc).__name__}")
        return []
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("schema_version"), str)
        or not re.fullmatch(r"1\.\d+", data["schema_version"])
        or data.get("kind")
        or data.get("comparison")
        or not isinstance(data.get("results"), list)
    ):
        print("  [Last30Days] 仅支持 agent JSON 1.x 普通研究结果")
        return []
    items = []
    for row in data["results"]:
        if not isinstance(row, dict):
            continue
        source = row.get("source")
        if source not in ("hn", "hackernews", "arxiv", "github", "techmeme", "web", "devto"):
            continue
        item = _article(
            row.get("title"), row.get("url"), row.get("published_at"), f"{source} · Last30Days",
        )
        if item:
            items.append(item)
    # 导出按相关性排序；先让近期文章入围，避免旧闻占满源级配额。
    return sorted(items, key=lambda item: item["_published_dt"], reverse=True)
