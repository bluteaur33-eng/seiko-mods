"""Payload samples in the exact format documented by each venue (values are illustrative)."""

BINANCE_KLINES = [
    [1733650200000, "225.10", "225.80", "224.90", "225.60", "15234.12", 1733651099999, "3434000.1", 8123, "8000.50", "1803000.2", "0"],
    [1733651100000, "225.60", "226.40", "225.40", "226.20", "18001.00", 1733651999999, "4070000.0", 9001, "10500.00", "2375000.0", "0"],
]
BINANCE_24H = {"symbol": "SOLUSDT", "priceChangePercent": "2.153", "lastPrice": "226.20", "volume": "8123456.10", "quoteVolume": "1834567890.12"}
BINANCE_PREMIUM = {"symbol": "SOLUSDT", "markPrice": "226.18000000", "indexPrice": "226.05123456", "lastFundingRate": "0.00010000", "nextFundingTime": 1733673600000, "interestRate": "0.00010000", "time": 1733651500000}
BINANCE_OI = {"openInterest": "9876543.21", "symbol": "SOLUSDT", "time": 1733651500000}
BINANCE_DEPTH = {"lastUpdateId": 1, "E": 1733651500100, "T": 1733651500090, "bids": [["226.19", "120.5"], ["226.18", "80.0"], ["226.00", "5000.0"]], "asks": [["226.21", "90.1"], ["226.22", "60.0"], ["226.50", "40.0"]]}
BINANCE_OI_HIST = [{"symbol": "SOLUSDT", "sumOpenInterest": "9800000.0", "sumOpenInterestValue": "2210000000.0", "timestamp": 1733651100000}]
BINANCE_FUNDING = [{"symbol": "SOLUSDT", "fundingTime": 1733644800000, "fundingRate": "0.00008500", "markPrice": "224.1"}]

BYBIT_TICKERS = {"retCode": 0, "retMsg": "OK", "result": {"category": "linear", "list": [{
    "symbol": "SOLUSDT", "lastPrice": "226.15", "indexPrice": "226.05", "markPrice": "226.16", "prevPrice24h": "221.40",
    "price24hPcnt": "0.021454", "highPrice24h": "228.0", "lowPrice24h": "219.5", "openInterest": "4567890.1",
    "openInterestValue": "1033000000.0", "turnover24h": "987654321.0", "volume24h": "4400000.0",
    "fundingRate": "0.0001", "nextFundingTime": "1733673600000", "fundingIntervalHour": "8"}]}}
BYBIT_KLINES = {"retCode": 0, "retMsg": "OK", "result": {"category": "linear", "symbol": "SOLUSDT", "list": [
    ["1733651100000", "225.60", "226.40", "225.40", "226.20", "9000.0", "2035000.0"],
    ["1733650200000", "225.10", "225.80", "224.90", "225.60", "8000.0", "1804000.0"]]}}

HL_META_CTX = [
    {"universe": [{"name": "BTC", "szDecimals": 5, "maxLeverage": 40}, {"name": "SOL", "szDecimals": 2, "maxLeverage": 20}]},
    [
        {"funding": "0.0000125", "openInterest": "12000.5", "prevDayPx": "97000.0", "dayNtlVlm": "1500000000.0", "premium": "0.0001", "oraclePx": "98000.0", "markPx": "98010.0", "midPx": "98005.0", "impactPxs": ["98000.0", "98010.0"], "dayBaseVlm": "15300.0"},
        {"funding": "0.0000110", "openInterest": "3456789.12", "prevDayPx": "221.0", "dayNtlVlm": "456000000.0", "premium": "0.00005", "oraclePx": "226.0", "markPx": "226.1", "midPx": "226.105", "impactPxs": ["226.1", "226.11"], "dayBaseVlm": "2010000.0"},
    ],
]
HL_L2 = {"coin": "SOL", "time": 1733651500000, "levels": [[{"px": "226.10", "sz": "500.0", "n": 3}], [{"px": "226.11", "sz": "420.0", "n": 2}]]}

BINANCE_WS_AGG = {"stream": "solusdt@aggTrade", "data": {"e": "aggTrade", "E": 1733651500000, "s": "SOLUSDT", "a": 1, "p": "226.20", "q": "15.5", "f": 1, "l": 2, "T": 1733651500000, "m": True}}
BINANCE_WS_LIQ = {"stream": "solusdt@forceOrder", "data": {"e": "forceOrder", "E": 1733651500000, "o": {"s": "SOLUSDT", "S": "SELL", "o": "LIMIT", "f": "IOC", "q": "100", "p": "225.0", "ap": "225.10", "X": "FILLED", "l": "100", "z": "100", "T": 1733651500000}}}
BYBIT_WS_TRADE = {"topic": "publicTrade.SOLUSDT", "type": "snapshot", "ts": 1733651500000, "data": [{"T": 1733651500000, "s": "SOLUSDT", "S": "Buy", "v": "12.3", "p": "226.21", "L": "PlusTick", "i": "x", "BT": False}]}
BYBIT_WS_LIQ = {"topic": "allLiquidation.SOLUSDT", "type": "snapshot", "ts": 1733651500000, "data": [{"T": 1733651500000, "s": "SOLUSDT", "S": "Sell", "v": "50", "p": "227.0"}]}
