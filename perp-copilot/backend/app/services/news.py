"""News intelligence: RSS ingestion, de-duplication and TRANSPARENT rule-based classification.

The classifier is keyword based so every label can be explained. Importance and
direction are kept separate: an important item is not automatically bullish/bearish.
"""
from __future__ import annotations

import calendar
import hashlib
import html
import re
from datetime import datetime, timezone
from typing import Any

import feedparser
import httpx

SOURCE_RELIABILITY = {
    "fed": "high", "bls": "high", "binance": "high", "bybit": "high", "solana": "high",
    "coindesk": "medium", "theblock": "medium", "decrypt": "medium", "cointelegraph": "medium",
}

ASSET_PATTERNS = {
    "SOL": r"\b(solana|sol)\b|jupiter|jito|phantom|raydium|pump\.fun",
    "BTC": r"\b(bitcoin|btc)\b",
    "ETH": r"\b(ethereum|ether|eth)\b",
}
CATEGORY_PATTERNS = {
    "macro_fed": r"\b(fomc|federal reserve|fed (chair|governor)|powell|interest rate|rate (cut|hike)|monetary policy)\b",
    "macro_data": r"\b(cpi|ppi|consumer price|producer price|nonfarm|payrolls|nfp|unemployment rate|jobs report|gdp|pce)\b",
    "listing": r"\b(will list|lists|listing|launches .* perpetual|new perpetual)\b",
    "delisting": r"\b(delist|delisting|will remove)\b",
    "regulation": r"\b(sec|cftc|regulat|lawsuit|court|ban|etf|approval|approve|congress|bill|mica)\b",
    "security": r"\b(hack|exploit|drained|outage|halt|downtime|vulnerability|attack)\b",
    "flows": r"\b(etf (inflow|outflow)s?|inflows?|outflows?|whale|treasury|reserve)\b",
}
BULLISH = r"\b(approv\w*|surge\w*|soar\w*|rall(y|ies)|record high|all-time high|inflows?|adopt\w*|partnership|upgrade|rate cut|cuts rates|eases?)\b"
BEARISH = r"\b(hack\w*|exploit\w*|drain\w*|outflows?|lawsuit|sue[sd]?|ban\w*|delist\w*|plunge\w*|crash\w*|sell-?off|outage|halt\w*|rate hike|hikes rates|liquidat\w*)\b"
RUMOR = r"\b(rumou?r|reportedly|sources say|according to sources|unconfirmed|speculat\w*|could|may|might|leak\w*)\b"
HIGH_IMPORTANCE = r"\b(fomc|cpi|nonfarm|payrolls|rate decision|etf approv\w*|hack\w*|exploit\w*|outage|delist\w*|sec (sues|charges))\b"


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    return re.sub(r"\s+", " ", text).strip()


def normalize_title(title: str) -> str:
    t = re.sub(r"[^a-z0-9 ]", " ", title.lower())
    return " ".join(w for w in t.split() if len(w) > 2)


def dedup_hash(title: str) -> str:
    return hashlib.sha256(normalize_title(title).encode()).hexdigest()


def similarity(a: str, b: str) -> float:
    sa, sb = set(normalize_title(a).split()), set(normalize_title(b).split())
    return len(sa & sb) / len(sa | sb) if sa and sb else 0.0


def classify(source: str, title: str, summary: str) -> dict[str, Any]:
    text = f"{title} {summary}".lower()
    assets = [a for a, p in ASSET_PATTERNS.items() if re.search(p, text)]
    cats = [c for c, p in CATEGORY_PATTERNS.items() if re.search(p, text)]
    if source in ("fed", "bls") and not cats:
        cats.append("macro_fed" if source == "fed" else "macro_data")
    if cats and any(c.startswith("macro") for c in cats) and not assets:
        assets = ["MACRO"]
    bull = len(re.findall(BULLISH, text))
    bear = len(re.findall(BEARISH, text))
    sentiment = "bullish" if bull > bear else "bearish" if bear > bull else "neutral"
    rumor = bool(re.search(RUMOR, title.lower()))
    importance = "low"
    if re.search(HIGH_IMPORTANCE, text) or "macro_fed" in cats or "macro_data" in cats or "security" in cats:
        importance = "high"
    elif cats or assets:
        importance = "medium"
    why = []
    if bull or bear:
        why.append(f"mots-clés haussiers: {bull}, baissiers: {bear}")
    if rumor:
        why.append("formulation de rumeur / non confirmée")
    return {
        "assets": assets,
        "categories": cats,
        "sentiment": sentiment,
        "importance": importance,
        "reliability": SOURCE_RELIABILITY.get(source, "low"),
        "is_rumor": rumor,
        "classification_basis": why or ["aucun mot-clé directionnel"],
    }


def parse_feed(source: str, content: bytes) -> list[dict[str, Any]]:
    d = feedparser.parse(content)
    items = []
    for e in d.entries[:50]:
        title = _clean(e.get("title", ""))
        if not title:
            continue
        ts = e.get("published_parsed") or e.get("updated_parsed")
        published = datetime.fromtimestamp(calendar.timegm(ts), tz=timezone.utc) if ts else datetime.now(timezone.utc)
        summary = _clean(e.get("summary", ""))[:600]
        items.append(
            {
                "source": source,
                "url": e.get("link", ""),
                "title": title,
                "summary": summary,
                "published_at": published,
                "dedup_hash": dedup_hash(title),
                **classify(source, title, summary),
            }
        )
    return items


async def fetch_feeds(feeds: list[str], client: httpx.AsyncClient) -> tuple[list[dict], list[str]]:
    items, errors = [], []
    for spec in feeds:
        source, _, url = spec.partition("|")
        try:
            r = await client.get(url, timeout=15, follow_redirects=True)
            r.raise_for_status()
            items.extend(parse_feed(source, r.content))
        except Exception as e:  # one broken feed must not stop the others
            errors.append(f"{source}: {e}")
    return items, errors


def merge_duplicates(items: list[dict], known_titles: list[str], threshold: float = 0.6) -> list[dict]:
    """Drop items whose title is near-identical to an already stored or earlier item; keep the oldest."""
    out: list[dict] = []
    for it in sorted(items, key=lambda x: x["published_at"]):
        dup = next((o for o in out if similarity(o["title"], it["title"]) >= threshold), None)
        if dup:
            dup.setdefault("duplicates", []).append(f"{it['source']}: {it['url']}")
            continue
        if any(similarity(k, it["title"]) >= threshold for k in known_titles):
            continue
        out.append(it)
    return out


def news_bias(items: list[dict], asset: str) -> dict[str, Any] | None:
    """Small directional input for the score: confirmed, relevant, recent news only (rumors excluded)."""
    w = {"high": 1.0, "medium": 0.5, "low": 0.2}
    rel = [i for i in items if (asset in i["assets"] or "MACRO" in i["assets"]) and not i["is_rumor"]]
    if not rel:
        return None
    v = sum(
        (1 if i["sentiment"] == "bullish" else -1 if i["sentiment"] == "bearish" else 0) * w[i["importance"]] * w[i["reliability"]]
        for i in rel
    )
    n = sum(w[i["importance"]] * w[i["reliability"]] for i in rel) or 1
    return {"value": max(-1, min(1, v / n)), "why": f"{len(rel)} actualités pertinentes (6h), rumeurs exclues"}
