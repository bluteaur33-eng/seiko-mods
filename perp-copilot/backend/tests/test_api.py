"""Integration: real FastAPI app + SQLite + in-memory cache."""
from contextlib import asynccontextmanager

import httpx
import pytest
import pyotp

from app import db as dbm
from app.cache import MemoryCache, k_analysis, k_ticker, set_cache
from app.main import create_app
from app.models import AdminUser
from app.security import hash_password

PWD = "correct horse battery staple"


@asynccontextmanager
async def _noop(app):
    yield


@pytest.fixture
async def client(tmp_path):
    dbm.init_engine(f"sqlite+aiosqlite:///{tmp_path}/t.db")
    await dbm.create_all()
    cache = MemoryCache()
    set_cache(cache)
    async with dbm.sessionmaker()() as db:
        db.add(AdminUser(username="me", password_hash=hash_password(PWD)))
        await db.commit()
    app = create_app(_noop)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        c.cache = cache
        yield c
    await dbm.dispose()


async def login(c, **kw):
    r = await c.post("/api/auth/login", json={"username": "me", "password": PWD, "device_name": "test", **kw})
    assert r.status_code == 200, r.text
    return r.json()


def auth(tok):
    return {"Authorization": f"Bearer {tok['access_token']}"}


async def test_protected_routes_need_auth(client):
    for path in ("/api/dashboard", "/api/signals", "/api/alerts", "/api/news", "/api/auth/sessions", "/api/paper/auto/stats"):
        assert (await client.get(path)).status_code == 401, path
    assert (await client.get("/api/dashboard", headers={"Authorization": "Bearer junk"})).status_code == 401


async def test_no_public_registration(client):
    for path in ("/api/auth/register", "/api/auth/signup", "/api/users"):
        assert (await client.post(path, json={})).status_code in (404, 405)


async def test_login_refresh_rotation_and_revoke(client):
    tok = await login(client)
    assert (await client.get("/api/dashboard", headers=auth(tok))).status_code == 200
    r = await client.post("/api/auth/refresh", json={"refresh_token": tok["refresh_token"]})
    assert r.status_code == 200
    new = r.json()
    # old refresh token is dead after rotation
    assert (await client.post("/api/auth/refresh", json={"refresh_token": tok["refresh_token"]})).status_code == 401
    # revoke the session -> access token rejected immediately even though the JWT is still valid
    other = await login(client)
    assert (await client.delete(f"/api/auth/sessions/{new['session_id']}", headers=auth(other))).status_code == 200
    assert (await client.get("/api/dashboard", headers=auth(new))).status_code == 401
    sessions = (await client.get("/api/auth/sessions", headers=auth(other))).json()
    assert [s["current"] for s in sessions] == [True]


async def test_lockout_after_failed_attempts(client):
    for _ in range(5):
        r = await client.post("/api/auth/login", json={"username": "me", "password": "wrong-password!!"})
        assert r.status_code == 401
    r = await client.post("/api/auth/login", json={"username": "me", "password": PWD})
    assert r.status_code == 423


async def test_totp_required_when_enabled(client):
    secret = pyotp.random_base32()
    async with dbm.sessionmaker()() as db:
        admin = (await db.execute(__import__("sqlalchemy").select(AdminUser))).scalar_one()
        admin.totp_secret = secret
        await db.commit()
    r = await client.post("/api/auth/login", json={"username": "me", "password": PWD})
    assert r.status_code == 401
    await login(client, totp=pyotp.TOTP(secret).now())


async def test_dashboard_reads_worker_snapshots(client):
    from tests.conftest import make_candles
    from app.analysis import engine
    res = engine.run("SOL-USDT-PERP", "binance", {"15m": make_candles("15m", 300), "1h": make_candles("1h", 300, sec=3600)})
    await client.cache.set_json(k_analysis("SOL-USDT-PERP"), res)
    await client.cache.set_json(k_ticker("SOL-USDT-PERP", "binance"), {"last": 226.2, "venue": "binance", "market": "perp"})
    tok = await login(client)
    d = (await client.get("/api/dashboard", headers=auth(tok))).json()
    sol = next(i for i in d["items"] if i["instrument"] == "SOL-USDT-PERP")
    assert sol["ticker"]["last"] == 226.2 and sol["analysis"]["scores"]["long"] >= 0
    btc = next(i for i in d["items"] if i["instrument"] == "BTC-USDT-PERP")
    assert btc["ticker"] is None and btc["analysis"] is None  # no data -> nothing invented
    r = await client.get("/api/market/SOL-USDT-PERP/analysis?timeframe=15m", headers=auth(tok))
    assert r.status_code == 200 and r.json()["timeframe"] == "15m"
    assert (await client.get("/api/market/BTC-USDT-PERP/analysis", headers=auth(tok))).status_code == 503
    assert (await client.get("/api/market/DOGE-USDT-PERP/analysis", headers=auth(tok))).status_code == 404


async def test_risk_and_paper_endpoints(client):
    tok = await login(client)
    r = await client.post("/api/risk/calculate", headers=auth(tok),
                          json={"direction": "short", "capital": 5000, "risk_pct": 1, "entry": 100, "stop": 102, "take_profits": [96]})
    assert r.status_code == 200 and r.json()["take_profits"][0]["gross_rr"] == 2.0
    bad = await client.post("/api/risk/calculate", headers=auth(tok),
                            json={"direction": "short", "capital": 5000, "risk_pct": 1, "entry": 100, "stop": 98})
    assert bad.status_code == 422
    t = await client.post("/api/paper/manual/trades", headers=auth(tok),
                          json={"instrument": "SOL-USDT-PERP", "direction": "long", "entry": 100, "stop": 98, "take_profits": [102, 104]})
    assert t.status_code == 200 and t.json()["simulated"] is True and t.json()["status"] == "pending"
    c = await client.post(f"/api/paper/manual/trades/{t.json()['id']}/cancel", headers=auth(tok))
    assert c.json()["status"] == "cancelled"
    st = (await client.get("/api/paper/manual/stats", headers=auth(tok))).json()
    assert st["simulated"] is True and st["equity"] == 10000


async def test_push_device_token_validation(client):
    tok = await login(client)
    assert (await client.post("/api/auth/push-device", headers=auth(tok), json={"expo_token": "nope"})).status_code == 422
    assert (await client.post("/api/auth/push-device", headers=auth(tok), json={"expo_token": "ExponentPushToken[abc123]"})).status_code == 200
