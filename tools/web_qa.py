# -*- coding: utf-8 -*-
"""
Algora 2.0 — Zero-API Web Knowledge & Weather (0 LLM Tokens, No API Keys)
- Weather via wttr.in JSON
- Factual Q&A via Wikipedia REST API + DuckDuckGo Instant Answer API
"""

import re
import urllib.parse

import httpx

_HEADERS = {"User-Agent": "AlgoraDesktopAssistant/2.0 (https://localhost)"}


def _clean_sentences(text: str, max_sentences: int = 2, max_chars: int = 280) -> str:
    s = re.sub(r"\s+", " ", (text or "")).strip()
    if not s:
        return ""
    parts = re.split(r"(?<=[.!?।])\s+", s)
    out = " ".join(parts[:max_sentences]).strip()
    if len(out) > max_chars:
        out = out[:max_chars].rsplit(" ", 1)[0].rstrip(".,") + "…"
    return out


def get_weather_info(city: str = "Dhaka") -> dict | None:
    """Fetch structured live weather from free no-key wttr.in API."""
    c = (city or "Dhaka").strip() or "Dhaka"
    try:
        url = f"https://wttr.in/{urllib.parse.quote(c)}?format=j1"
        resp = httpx.get(url, headers=_HEADERS, timeout=5.0)
        resp.raise_for_status()
        data = resp.json()
        cur = (data.get("current_condition") or [{}])[0]
        area_list = data.get("nearest_area") or [{}]
        area_name = ((area_list[0].get("areaName") or [{}])[0]).get("value") or c
        return {
            "city": area_name,
            "temp_c": str(cur.get("temp_C", "?")),
            "feels_c": str(cur.get("FeelsLikeC", cur.get("temp_C", "?"))),
            "humidity": str(cur.get("humidity", "?")),
            "wind_kmph": str(cur.get("windspeedKmph", "?")),
            "desc": ((cur.get("weatherDesc") or [{}])[0]).get("value", "Clear"),
        }
    except Exception:
        return None


def get_weather(city: str = "Dhaka", lang: str = "bn") -> str:
    """Fetch live weather from free no-key wttr.in API."""
    c = (city or "Dhaka").strip() or "Dhaka"
    info = get_weather_info(c)
    if not info:
        if lang == "en":
            return f"Couldn't fetch weather for {c} right now."
        return f"এই মুহূর্তে {c}-এর আবহাওয়া আনা যায়নি।"

    if lang == "en":
        return (
            f"{info['city']}: {info['temp_c']}°C (feels like {info['feels_c']}°C), "
            f"{info['desc']}, humidity {info['humidity']}%."
        )
    return (
        f"{info['city']}-এর আবহাওয়া: {info['temp_c']}°C (অনুভূত {info['feels_c']}°C), "
        f"{info['desc']}, আর্দ্রতা {info['humidity']}%।"
    )


def wiki_lookup(query: str, lang: str = "bn") -> str | None:
    """Look up factual summary on Wikipedia (0 API key, 0 LLM tokens)."""
    q = (query or "").strip()
    if not q or len(q) < 2:
        return None

    has_bn = any("\u0980" <= c <= "\u09FF" for c in q)
    wiki_langs = ["bn", "en"] if (has_bn or lang == "bn") else ["en"]
    if has_bn:
        wiki_langs = ["bn", "en"]
    elif lang == "en":
        wiki_langs = ["en"]
    else:
        wiki_langs = ["en", "bn"]

    for wl in wiki_langs:
        try:
            title_q = urllib.parse.quote(q.replace(" ", "_"))
            url = f"https://{wl}.wikipedia.org/api/rest_v1/page/summary/{title_q}"
            resp = httpx.get(url, headers=_HEADERS, timeout=4.5, follow_redirects=True)
            if resp.status_code == 200:
                data = resp.json()
                if data.get("type") != "disambiguation":
                    extract = _clean_sentences(data.get("extract", ""))
                    if extract:
                        return extract

            # Search fallback via opensearch
            search_url = f"https://{wl}.wikipedia.org/w/api.php"
            sr = httpx.get(
                search_url,
                params={"action": "opensearch", "search": q, "limit": 2, "format": "json"},
                headers=_HEADERS,
                timeout=4.5,
            )
            if sr.status_code == 200:
                arr = sr.json()
                titles = arr[1] if isinstance(arr, list) and len(arr) > 1 else []
                for t in titles:
                    sum_url = f"https://{wl}.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(t.replace(' ', '_'))}"
                    r2 = httpx.get(sum_url, headers=_HEADERS, timeout=4.5, follow_redirects=True)
                    if r2.status_code == 200:
                        d2 = r2.json()
                        if d2.get("type") != "disambiguation":
                            ext2 = _clean_sentences(d2.get("extract", ""))
                            if ext2:
                                return ext2
        except Exception:
            continue
    return None


def ddg_instant(query: str) -> str | None:
    """Query DuckDuckGo Instant Answer API (free, no key)."""
    q = (query or "").strip()
    if not q:
        return None
    try:
        resp = httpx.get(
            "https://api.duckduckgo.com/",
            params={"q": q, "format": "json", "no_html": "1", "skip_disambig": "1"},
            headers=_HEADERS,
            timeout=4.5,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        for key in ("Answer", "AbstractText", "Definition"):
            val = (data.get(key) or "").strip()
            if val:
                return _clean_sentences(val)
    except Exception:
        pass
    return None


def clean_factual_query(text: str) -> str:
    """Strip common question wrappers to extract the core entity/topic."""
    q = (text or "").strip().rstrip("?!।")
    # English prefixes
    q = re.sub(
        r"^(?:what is|what's|who is|who's|where is|tell me about|define|explain)\s+(?:the\s+|a\s+|an\s+)?",
        "",
        q,
        flags=re.IGNORECASE,
    )
    # Bangla suffixes/prefixes
    for suffix in (
        "সম্পর্কে বলো", "সম্পর্কে বল", "কাকে বলে", "বলতে কী বোঝায়",
        "কী", "কি", "কে", "কোথায়", "কেন", "ব্যাখ্যা করো",
    ):
        if q.endswith(" " + suffix):
            q = q[: -len(suffix)].strip()
    return q.strip()


def answer_factual(query: str, lang: str = "bn") -> str | None:
    """Try Wikipedia then DuckDuckGo Instant Answer without using any LLM tokens."""
    topic = clean_factual_query(query)
    if not topic or len(topic) < 2:
        return None
    ans = wiki_lookup(topic, lang=lang)
    if ans:
        return ans
    return ddg_instant(topic)
