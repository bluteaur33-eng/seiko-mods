from datetime import datetime, timedelta, timezone

import pytest

from app import db as dbm
from app.cache import MemoryCache
from app.config import get_settings
from app.models import Alert
from app.services import alert_rules, paper
from app.services.alerts import lock_screen_text, raise_alert


@pytest.fixture
async def db(tmp_path):
    dbm.init_engine(f"sqlite+aiosqlite:///{tmp_path}/p.db")
    await dbm.create_all()
    async with dbm.sessionmaker()() as s:
        yield s
    await dbm.dispose()


async def test_paper_lifecycle_tp_then_stop(db):
    t = await paper.open_trade(db, source="manual", instrument="SOL-USDT-PERP", direction="long", entry=100, stop=98,
                               take_profits=[102, 104], quantity=10)
    now = datetime.now(timezone.utc)
    paper.step(t, 101, 99.5, now)  # fills
    assert t.status == "open" and t.fill_price == 100
    paper.step(t, 102.5, 100.5, now)  # TP1 (62.5% of 2 targets split)
    assert t.tp_hit == [True, False] and t.remaining_qty < 10
    paper.step(t, 100.5, 97.0, now)  # stop on the rest
    assert t.status == "closed" and t.exit_reason == "stop_after_tp"
    await db.commit()
    st = await paper.statistics(db, "manual")
    assert st["trades_closed"] == 1 and st["simulated"] is True


async def test_paper_short_stop_first_when_ambiguous(db):
    t = await paper.open_trade(db, source="manual", instrument="X", direction="short", entry=100, stop=102, take_profits=[96], quantity=1)
    now = datetime.now(timezone.utc)
    paper.step(t, 100, 100, now)
    paper.step(t, 103, 95, now)  # both stop and TP inside the range -> conservative: stop
    assert t.exit_reason == "stop_loss" and t.realized_pnl < 0


async def test_paper_expiry(db):
    t = await paper.open_trade(db, source="manual", instrument="X", direction="long", entry=100, stop=99, take_profits=[105], quantity=1, expiry_hours=1)
    paper.step(t, 110, 105, datetime.now(timezone.utc) + timedelta(hours=2))
    assert t.status == "expired"


async def test_alert_cooldown_dedup(db):
    cache, s = MemoryCache(), get_settings()
    kw = dict(kind="x", priority="low", title="t", body="b", reason="r", dedup_key="k")
    assert await raise_alert(db, cache, s, **kw) is not None
    assert await raise_alert(db, cache, s, **kw) is None


def test_lock_screen_is_discreet():
    a = Alert(kind="signal", priority="high", title="SOL LONG CONFIRMED", body="Zone 142.5", reason="", dedup_key="k")
    title, body = lock_screen_text(a, True)
    assert "SOL" not in title + body and "142" not in title + body and "LONG" not in title + body


def test_signal_alert_only_on_upgrade():
    sig = {"instrument": "SOL-USDT-PERP", "direction": "LONG", "status": "SETUP", "timeframe": "15m", "entry_low": 1, "entry_high": 2,
           "stop_loss": 0.5, "score": 66, "justification": ["a"], "strategy": "trend_pullback"}
    assert alert_rules.signal_alert(sig, None)["priority"] == "medium"
    assert alert_rules.signal_alert(sig, "SETUP") is None
    assert alert_rules.signal_alert(sig, "CONFIRMED") is None
    assert alert_rules.signal_alert({**sig, "status": "CONFIRMED"}, "SETUP")["priority"] == "high"


def test_market_alert_oi_and_reason():
    out = alert_rules.market_alerts("SOL-USDT-PERP", None, {"timeframes": {}}, None, {"oi": {"change_1h_pct": 4.2, "quadrant": {"label": "Prix ↑ + OI ↑"}}})
    assert out and out[0]["kind"] == "open_interest" and out[0]["reason"]
