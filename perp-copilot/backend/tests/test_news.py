from datetime import datetime, timezone

from app.services import news


def test_classification_explainable():
    c = news.classify("coindesk", "Solana ETF approval sends SOL soaring", "")
    assert "SOL" in c["assets"] and c["sentiment"] == "bullish" and c["importance"] == "high"
    c2 = news.classify("cointelegraph", "Exchange hack drains $50M in ETH", "")
    assert c2["sentiment"] == "bearish" and "security" in c2["categories"]


def test_importance_is_not_direction():
    c = news.classify("fed", "FOMC statement", "Federal Reserve issues FOMC statement")
    assert c["importance"] == "high" and c["sentiment"] == "neutral" and c["assets"] == ["MACRO"]


def test_rumor_flag():
    assert news.classify("decrypt", "Binance reportedly plans to list new token", "")["is_rumor"]


def test_dedup_merges_similar_titles():
    now = datetime.now(timezone.utc)
    items = [
        {"title": "Solana network suffers major outage", "source": "a", "url": "u1", "published_at": now},
        {"title": "Solana network suffers a major outage today", "source": "b", "url": "u2", "published_at": now},
        {"title": "Bitcoin ETF inflows hit record", "source": "c", "url": "u3", "published_at": now},
    ]
    out = news.merge_duplicates(items, [])
    assert len(out) == 2 and out[0]["duplicates"] == ["b: u2"]


def test_parse_rss():
    rss = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>
    <item><title>Ethereum upgrade goes live</title><link>https://x/1</link><pubDate>Mon, 07 Dec 2026 10:00:00 GMT</pubDate><description>&lt;p&gt;ETH devs&lt;/p&gt;</description></item>
    </channel></rss>"""
    items = news.parse_feed("decrypt", rss)
    assert items[0]["title"] == "Ethereum upgrade goes live" and items[0]["summary"] == "ETH devs" and "ETH" in items[0]["assets"]


def test_news_bias_excludes_rumors():
    items = [{"assets": ["SOL"], "is_rumor": True, "sentiment": "bullish", "importance": "high", "reliability": "high"}]
    assert news.news_bias(items, "SOL") is None
