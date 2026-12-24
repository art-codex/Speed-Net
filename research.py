"""Provider-backed public research with bounded caching and transparent analysis."""

from __future__ import annotations

import json
import hashlib
import os
import re
import threading
import time
from collections import Counter
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

MAX_RESULTS = 8
CACHE_TTL_SECONDS = 120
CACHE_MAX_ENTRIES = 128
REQUEST_TIMEOUT_SECONDS = 8

POSITIVE_WORDS = {
    "good", "great", "love", "best", "useful", "helpful", "easy", "excellent",
    "عالی", "خوب", "بهترین", "مفید", "راحت", "دوست", "موفق", "سریع", "کیفیت",
}
NEGATIVE_WORDS = {
    "bad", "hate", "worst", "useless", "hard", "broken", "poor", "slow",
    "بد", "ضعیف", "بدترین", "مشکل", "سخت", "افتضاح", "کند", "نامناسب", "هزینه",
}
STOP_WORDS = {
    "about", "after", "again", "also", "and", "are", "because", "been", "before",
    "being", "but", "can", "could", "from", "have", "into", "just", "more", "most",
    "not", "our", "out", "over", "some", "than", "that", "the", "their", "there",
    "these", "they", "this", "through", "under", "very", "was", "were", "what",
    "when", "where", "which", "who", "will", "with", "would", "you", "your",
    "برای", "از", "است", "این", "آن", "یک", "به", "در", "را", "که", "و", "یا",
    "های", "ها", "می", "شود", "کرد", "کرده", "روی", "تا", "اما", "اگر", "هم",
}

_cache = {}
_cache_lock = threading.Lock()


class ProviderError(Exception):
    """A provider is unavailable or returned an unusable response."""


def _request_json(url, headers=None):
    request = Request(url, headers=headers or {"User-Agent": "RavandResearch/1.0"})
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            if response.status != 200:
                raise ProviderError("سرویس منبع پاسخ معتبر نداد.")
            return json.loads(response.read(2_000_000).decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        raise ProviderError("اتصال به منبع برقرار نشد.") from exc


def _result(title, url, snippet, source, kind="page", published_at=None, extra=None):
    return {
        "title": str(title or "بدون عنوان")[:240],
        "url": str(url or ""),
        "snippet": str(snippet or "")[:1200],
        "source": source,
        "kind": kind,
        "publishedAt": published_at,
        **(extra or {}),
    }


def _wikipedia_search(query, language):
    params = urlencode({
        "action": "query",
        "list": "search",
        "srsearch": query,
        "srlimit": MAX_RESULTS,
        "format": "json",
        "utf8": 1,
    })
    payload = _request_json(f"https://{language}.wikipedia.org/w/api.php?{params}")
    pages = payload.get("query", {}).get("search", [])
    output = []
    for page in pages:
        page_title = page.get("title", "")
        page_url = "https://" + language + ".wikipedia.org/wiki/" + page_title.replace(" ", "_")
        snippet = re.sub(r"<[^>]*>", "", page.get("snippet", ""))
        output.append(_result(page_title, page_url, snippet, f"Wikipedia · {language}"))
    return output


def _brave_search(query):
    key = os.getenv("BRAVE_SEARCH_API_KEY", "").strip()
    if not key:
        return []
    params = urlencode({"q": query, "count": MAX_RESULTS})
    payload = _request_json(
        f"https://api.search.brave.com/res/v1/web/search?{params}",
        {"Accept": "application/json", "X-Subscription-Token": key},
    )
    results = payload.get("web", {}).get("results", [])
    return [
        _result(item.get("title"), item.get("url"), item.get("description"), "وب عمومی")
        for item in results[:MAX_RESULTS]
        if item.get("url", "").startswith(("https://", "http://"))
    ]


def _youtube_search(query):
    key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not key:
        return []
    params = urlencode({
        "part": "snippet",
        "type": "video",
        "maxResults": 5,
        "q": query,
        "key": key,
    })
    payload = _request_json(f"https://www.googleapis.com/youtube/v3/search?{params}")
    videos = []
    warnings = []
    for item in payload.get("items", [])[:5]:
        video_id = item.get("id", {}).get("videoId")
        snippet = item.get("snippet", {})
        if not video_id:
            continue
        try:
            comments = _youtube_comments(video_id, key)
        except ProviderError:
            comments = []
            if not warnings:
                warnings.append("دریافت نظرهای عمومی برای بخشی از ویدئوها ممکن نبود.")
        videos.append(_result(
            snippet.get("title"),
            f"https://www.youtube.com/watch?v={video_id}",
            snippet.get("description"),
            "YouTube",
            extra={"comments": comments},
        ))
    return videos, warnings


def _youtube_comments(video_id, key):
    params = urlencode({
        "part": "snippet",
        "videoId": video_id,
        "maxResults": 10,
        "order": "relevance",
        "textFormat": "plainText",
        "key": key,
    })
    payload = _request_json(f"https://www.googleapis.com/youtube/v3/commentThreads?{params}")
    comments = []
    for item in payload.get("items", []):
        comment = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
        text = comment.get("textDisplay", "")
        if text:
            comments.append(str(text)[:500])
    return comments


def _sentiment(text):
    words = set(re.findall(r"[\w\u0600-\u06ff]+", text.lower()))
    positive = len(words & POSITIVE_WORDS)
    negative = len(words & NEGATIVE_WORDS)
    if positive > negative:
        return "positive"
    if negative > positive:
        return "negative"
    return "neutral"


def _insights(query, results):
    comments = [comment for result in results for comment in result.get("comments", [])]
    comment_scores = Counter(_sentiment(comment) for comment in comments)
    corpus = " ".join(
        [result["title"] + " " + result["snippet"] for result in results]
        + comments
    ).lower()
    tokens = re.findall(r"[\w\u0600-\u06ff]{3,}", corpus)
    themes = [
        {"term": term, "count": count}
        for term, count in Counter(
            token for token in tokens if token not in STOP_WORDS and not token.isdigit()
        ).most_common(6)
    ]
    return {
        "resultCount": len(results),
        "commentCount": len(comments),
        "commentSentiment": dict(comment_scores),
        "themes": themes,
        "ideas": [
            f"یک محتوای کوتاه با پاسخ روشن به این پرسش بسازید: «{query} چیست و چرا اهمیت دارد؟»",
            (
                f"دربارهٔ «{query}» از زاویهٔ «{themes[0]['term']}» مثال و شواهد بیاورید."
                if themes else f"دو دیدگاه متفاوت دربارهٔ «{query}» را کنار هم بگذارید."
            ),
            f"یک راهنمای مرحله‌به‌مرحله دربارهٔ «{query}» تهیه کنید و هر ادعا را به منبع پیوند دهید.",
        ],
        "draftReview": {
            "strong": f"نسخهٔ قوی‌تر: «{query}؛ آنچه شواهد و تجربه‌های واقعی نشان می‌دهند» — یک نمونهٔ مشخص و پیوند منبع اضافه کنید.",
            "risk": f"نسخهٔ ضعیف‌تر: ادعای قطعی دربارهٔ «{query}» بدون نمونه، زمینه یا منبع؛ از تعمیم چند نتیجه به همهٔ مخاطبان پرهیز کنید.",
        },
        "notice": (
            "احساسات فقط از متن نظرهای عمومیِ دریافت‌شده تخمین زده می‌شود؛ "
            "نمونه‌ها محدودند و نمایندهٔ کل کاربران نیستند."
            if comments else
            "نظر عمومیِ قابل‌تحلیل از این جست‌وجو دریافت نشد؛ این تحلیل، نظر مخاطبان را نشان نمی‌دهد."
        ),
    }


def _cache_get(key):
    now = time.monotonic()
    with _cache_lock:
        entry = _cache.get(key)
        if entry and now - entry[0] < CACHE_TTL_SECONDS:
            return entry[1]
        if entry:
            _cache.pop(key, None)
    return None


def _cache_set(key, value):
    now = time.monotonic()
    with _cache_lock:
        expired = [item for item, entry in _cache.items() if now - entry[0] >= CACHE_TTL_SECONDS]
        for item in expired:
            _cache.pop(item, None)
        if len(_cache) >= CACHE_MAX_ENTRIES:
            oldest = min(_cache, key=lambda item: _cache[item][0])
            _cache.pop(oldest, None)
        _cache[key] = (now, value)


def search_research(query, sources=None):
    query = " ".join(str(query or "").split())
    if not query:
        raise ValueError("موضوع جست‌وجو را وارد کنید.")
    if len(query) > 180:
        raise ValueError("موضوع جست‌وجو باید حداکثر ۱۸۰ نویسه باشد.")

    selected = tuple(sorted(set(("wikipedia", "web", "youtube") if sources is None else sources)))
    allowed = {"wikipedia", "web", "youtube"}
    if not selected or not set(selected).issubset(allowed):
        raise ValueError("منبع جست‌وجوی نامعتبر است.")
    provider_fingerprints = tuple(
        hashlib.sha256(os.getenv(name, "").encode()).hexdigest()[:12]
        for name in ("BRAVE_SEARCH_API_KEY", "YOUTUBE_API_KEY")
    )
    cache_key = (query.casefold(), selected, provider_fingerprints)
    cached = _cache_get(cache_key)
    if cached is not None:
        return {**cached, "cached": True}

    results = []
    warnings = []
    for source in selected:
        if source == "wikipedia":
            for language in ("fa", "en"):
                try:
                    results.extend(_wikipedia_search(query, language))
                except ProviderError as exc:
                    warnings.append(f"Wikipedia ({language}): {exc}")
        elif source == "web":
            if not os.getenv("BRAVE_SEARCH_API_KEY", "").strip():
                warnings.append("جست‌وجوی وب فعال نیست؛ BRAVE_SEARCH_API_KEY تنظیم نشده است.")
            else:
                try:
                    results.extend(_brave_search(query))
                except ProviderError as exc:
                    warnings.append(f"وب عمومی: {exc}")
        elif source == "youtube":
            if not os.getenv("YOUTUBE_API_KEY", "").strip():
                warnings.append("YouTube فعال نیست؛ YOUTUBE_API_KEY تنظیم نشده است.")
            else:
                try:
                    videos, youtube_warnings = _youtube_search(query)
                    results.extend(videos)
                    warnings.extend(youtube_warnings)
                except ProviderError as exc:
                    warnings.append(f"YouTube: {exc}")

    result = {
        "query": query,
        "results": results[:MAX_RESULTS * len(selected)],
        "insights": _insights(query, results),
        "warnings": warnings,
        "cached": False,
    }
    _cache_set(cache_key, result)
    return result


def provider_status():
    return {
        "wikipedia": True,
        "web": bool(os.getenv("BRAVE_SEARCH_API_KEY", "").strip()),
        "youtube": bool(os.getenv("YOUTUBE_API_KEY", "").strip()),
    }
