"""Application settings, loaded from environment variables (see .env.example)."""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    env: str = "production"
    log_level: str = "INFO"

    # --- Security -----------------------------------------------------------
    jwt_secret: str = Field(..., min_length=32)
    jwt_issuer: str = "perp-copilot"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    session_idle_days: int = 7  # refresh token unused for N days -> session expires
    login_max_attempts: int = 5
    login_lockout_minutes: int = 15
    cors_origins: list[str] = []

    # --- Storage ------------------------------------------------------------
    database_url: str = "postgresql+asyncpg://copilot:copilot@postgres:5432/copilot"
    redis_url: str = "redis://redis:6379/0"

    # --- Markets ------------------------------------------------------------
    # Instrument keys: BASE-QUOTE-PERP. SOL first: it is the priority asset.
    watchlist: list[str] = ["SOL-USDT-PERP", "SOL-USDC-PERP", "BTC-USDT-PERP", "ETH-USDT-PERP"]
    # Venue used for candle/indicator analysis. binance gives taker-buy volume per candle (CVD).
    primary_venue: str = "binance"
    enabled_venues: list[str] = ["binance", "bybit", "hyperliquid"]
    analysis_timeframes: list[str] = ["1m", "5m", "15m", "1h", "4h", "1d"]

    binance_fapi_url: str = "https://fapi.binance.com"
    binance_ws_url: str = "wss://fstream.binance.com/stream"
    bybit_api_url: str = "https://api.bybit.com"
    bybit_ws_url: str = "wss://stream.bybit.com/v5/public/linear"
    hyperliquid_api_url: str = "https://api.hyperliquid.xyz"

    # --- Worker cadence (seconds) -------------------------------------------
    ticker_interval: int = 5
    orderbook_interval: int = 3
    analysis_interval: int = 30
    derivatives_interval: int = 60
    news_interval: int = 180
    onchain_interval: int = 300

    # --- News ---------------------------------------------------------------
    news_feeds: list[str] = [
        "coindesk|https://www.coindesk.com/arc/outboundfeeds/rss/",
        "cointelegraph|https://cointelegraph.com/rss",
        "decrypt|https://decrypt.co/feed",
        "theblock|https://www.theblock.co/rss.xml",
        "solana|https://solana.com/news/rss.xml",
        "fed|https://www.federalreserve.gov/feeds/press_all.xml",
        "bls|https://www.bls.gov/feed/bls_latest.rss",
    ]

    # --- Solana on-chain ----------------------------------------------------
    solana_rpc_url: str = "https://api.mainnet-beta.solana.com"
    # "label|address" pairs YOU verified yourself (e.g. exchange hot wallets). Never guessed.
    solana_watch_wallets: list[str] = []
    solana_whale_threshold_sol: float = 25_000
    defillama_api_url: str = "https://api.llama.fi"

    # --- Push notifications -------------------------------------------------
    expo_push_url: str = "https://exp.host/--/api/v2/push/send"
    expo_access_token: str | None = None
    push_discreet: bool = True  # lock-screen text never contains prices / directions
    alert_cooldown_minutes: int = 30

    # --- Monitoring ---------------------------------------------------------
    sentry_dsn: str | None = None

    @field_validator("primary_venue")
    @classmethod
    def _venue(cls, v: str) -> str:
        if v not in {"binance", "bybit", "hyperliquid"}:
            raise ValueError("primary_venue must be binance, bybit or hyperliquid")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
