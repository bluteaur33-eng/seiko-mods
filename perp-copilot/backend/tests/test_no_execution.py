"""Non-negotiable: the codebase must contain no order-execution capability."""
import inspect
import pathlib
import re

import app.connectors.binance as b
import app.connectors.bybit as y
import app.connectors.hyperliquid as h

ROOT = pathlib.Path(__file__).resolve().parents[1] / "app"
FORBIDDEN = [
    r"/fapi/v\d/order", r"/fapi/v\d/batchOrders", r"/fapi/v\d/leverage", r"/api/v3/order",
    r"/v5/order", r"/v5/position/(set|trading-stop)", r"X-MBX-APIKEY", r"X-BAPI-API-KEY", r"X-BAPI-SIGN",
    r"[\"']/exchange[\"']", r"sign_l1_action", r"eth_account", r"private_key", r"mnemonic", r"seed phrase",
]


def test_no_order_endpoints_or_signing_in_source():
    for f in ROOT.rglob("*.py"):
        text = f.read_text()
        for pat in FORBIDDEN:
            assert not re.search(pat, text, re.I), f"{pat} found in {f}"


def test_connectors_expose_only_read_methods():
    for mod, cls in ((b, b.BinanceFutures), (y, y.BybitLinear), (h, h.Hyperliquid)):
        names = [n for n, _ in inspect.getmembers(cls, inspect.isfunction) if not n.startswith("_")]
        for n in names:
            assert not re.search(r"(^|_)orders?($|_)|cancel|place|leverage|withdraw|transfer|^trade$|^submit", n), f"{cls.__name__}.{n}"
