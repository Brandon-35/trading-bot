"""Crypto headlines from public RSS feeds, passed to the LLM as market context (data, not instructions)."""
import datetime
import email.utils
import hashlib
import logging
import time
import xml.etree.ElementTree as ET

import httpx

log = logging.getLogger("news")
FEEDS = {"cointelegraph": "https://cointelegraph.com/rss", "decrypt": "https://decrypt.co/feed",
         "theblock": "https://www.theblock.co/rss.xml",
         # 2026-12-21 from the dev Mac: coindesk answers 429 (Vercel challenge), bitcoinmagazine 403/WAF page; both
         # may pass from the server. A blocked feed is skipped like any failing feed.
         "coindesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
         "bitcoinmagazine": "https://bitcoinmagazine.com/feed"}
BINANCE_ANN = ("https://www.binance.com/bapi/composite/v1/public/cms/article/list/query"
               "?type=1&catalogId=48&pageNo=1&pageSize=10")   # public JSON, "New Cryptocurrency Listing"; no RSS exists


def _item(source: str, title: str, age: float) -> dict:
    title = " ".join(title.split())[:200]
    return {"id": hashlib.sha1(f"{source}|{title}".encode()).hexdigest()[:8], "source": source,
            "age_h": round(age, 1), "title": title}


def parse_binance(data: dict, now: float, max_age_h: float) -> list[dict]:
    out = []
    for a in ((data.get("data") or {}).get("catalogs") or [{}])[0].get("articles") or []:
        age = (now - a["releaseDate"] / 1000) / 3600
        if a.get("title") and 0 <= age <= max_age_h:
            out.append(_item("binance", a["title"], age))
    return out


def parse(xml: str, source: str, now: float, max_age_h: float) -> list[dict]:
    out = []
    for item in ET.fromstring(xml).iter("item"):
        title, date = (item.findtext("title") or "").strip(), item.findtext("pubDate")
        try:
            d = email.utils.parsedate_to_datetime(date)
            if d.tzinfo is None:   # "-0000" parses as naive; RSS dates are UTC then
                d = d.replace(tzinfo=datetime.timezone.utc)
            age = (now - d.timestamp()) / 3600
        except (TypeError, ValueError):
            continue
        if title and 0 <= age <= max_age_h:
            out.append(_item(source, title, age))
    return out


def headlines(limit: int = 20, max_age_h: float = 12) -> list[dict]:
    """Newest headlines across feeds; a feed that fails is skipped (news is optional context)."""
    items, now = [], time.time()
    for source, url in FEEDS.items():
        try:
            r = httpx.get(url, timeout=5, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            if len(r.content) > 2_000_000:     # a feed is ~100 KB; a huge body is not news, skip it unparsed
                raise ValueError("feed too large")
            items += parse(r.text, source, now, max_age_h)
        except Exception as e:
            log.warning("news %s failed: %s", source, type(e).__name__)
    try:
        r = httpx.get(BINANCE_ANN, timeout=5, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        items += parse_binance(r.json(), now, max_age_h)
    except Exception as e:
        log.warning("news binance failed: %s", type(e).__name__)
    return sorted(items, key=lambda i: i["age_h"])[:limit]


if __name__ == "__main__":
    for h in headlines():
        print(h)
