# -*- coding: utf-8 -*-
"""
Algora 2.0 — News Tool (Dynamic env key + RSS fallback with Sports feed)
"""

import xml.etree.ElementTree as ET

import requests

from core.env_manager import get_env

RSS_FEEDS = {
    "bd": "https://feeds.bbci.co.uk/bengali/rss.xml",
    "tech": "https://feeds.feedburner.com/TechCrunch",
    "world": "https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
    "sports": "https://feeds.bbci.co.uk/sport/rss.xml",
}


def get_news(topic: str = "bangladesh", count: int = 5) -> list[str]:
    """Return list of news headlines (NewsAPI when key is set, else free RSS)."""
    api_key = get_env("NEWS_API_KEY", "").strip()
    if api_key:
        try:
            return _newsapi(topic, count, api_key)
        except Exception as e:
            print(f"[NewsAPI] {e} → RSS fallback")
    return _rss_news(topic, count)


def _newsapi(topic: str, count: int, api_key: str) -> list[str]:
    query_map = {
        "bangladesh": "bangladesh",
        "tech": "technology",
        "world": "world",
        "sports": "sports",
        "business": "business",
    }
    q = query_map.get(topic.lower(), topic)

    url = "https://newsapi.org/v2/top-headlines"
    params = {
        "apiKey": api_key,
        "q": q,
        "language": "en",
        "pageSize": count,
    }
    resp = requests.get(url, params=params, timeout=8)
    data = resp.json()
    if data.get("status") != "ok":
        raise Exception(data.get("message", "NewsAPI error"))

    headlines = []
    for art in data.get("articles", [])[:count]:
        title = art.get("title", "").split(" - ")[0].strip()
        if title:
            headlines.append(title)
    return headlines


def _rss_news(topic: str, count: int) -> list[str]:
    """Parse RSS feed — zero API key required."""
    feed_map = {
        "bangladesh": RSS_FEEDS["bd"],
        "tech": RSS_FEEDS["tech"],
        "world": RSS_FEEDS["world"],
        "sports": RSS_FEEDS["sports"],
    }
    url = feed_map.get(topic.lower(), RSS_FEEDS["world"])

    try:
        resp = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        items = root.findall(".//item")[:count]
        headlines = []
        for item in items:
            title = (item.findtext("title") or "").strip()
            if title:
                headlines.append(title)
        return headlines
    except Exception as e:
        return [f"নিউজ আনতে পারিনি: {e}"]


def format_news_response(headlines: list[str], topic: str = "") -> str:
    """Format headlines into readable Bangla response."""
    if not headlines:
        return "এই মুহূর্তে কোনো নিউজ পাইনি।"

    label = {
        "bangladesh": "বাংলাদেশের",
        "tech": "টেকনোলজির",
        "world": "বিশ্বের",
        "sports": "খেলাধুলার",
    }.get(topic.lower(), "আজকের")

    lines = [f"{label} সর্বশেষ খবর:"]
    for i, h in enumerate(headlines, 1):
        lines.append(f"{i}. {h}")
    return "\n".join(lines)
