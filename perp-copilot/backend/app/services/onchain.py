"""Solana on-chain context.

- Ecosystem metrics (TVL, DEX volume) from DefiLlama public API.
- Balance changes of wallets YOU list (SOLANA_WATCH_WALLETS), via standard JSON-RPC getBalance.
A transfer is reported as a transfer: never as an intention to buy or sell.
"""
from __future__ import annotations

import time
from typing import Any

import httpx

LAMPORTS = 1_000_000_000


async def ecosystem(client: httpx.AsyncClient, llama_url: str) -> dict[str, Any]:
    out: dict[str, Any] = {"source": "DefiLlama", "ts": int(time.time() * 1000)}
    try:
        r = await client.get(f"{llama_url}/v2/historicalChainTvl/Solana", timeout=15)
        r.raise_for_status()
        tvl = r.json()
        out["tvl_usd"] = tvl[-1]["tvl"]
        if len(tvl) > 7:
            out["tvl_change_7d_pct"] = round((tvl[-1]["tvl"] / tvl[-8]["tvl"] - 1) * 100, 2)
        out["tvl_series"] = [{"date": p["date"], "tvl": p["tvl"]} for p in tvl[-90:]]
    except Exception as e:
        out["tvl_error"] = str(e)
    try:
        r = await client.get(
            f"{llama_url}/overview/dexs/solana",
            params={"excludeTotalDataChart": "true", "excludeTotalDataChartBreakdown": "true"},
            timeout=15,
        )
        r.raise_for_status()
        d = r.json()
        out["dex_volume_24h_usd"] = d.get("total24h")
        out["dex_volume_change_1d_pct"] = d.get("change_1d")
        protos = sorted(d.get("protocols", []), key=lambda p: -(p.get("total24h") or 0))[:8]
        out["top_dexs"] = [{"name": p.get("displayName") or p.get("name"), "volume_24h": p.get("total24h")} for p in protos]
    except Exception as e:
        out["dex_error"] = str(e)
    return out


def parse_wallets(specs: list[str]) -> list[tuple[str, str]]:
    out = []
    for s in specs:
        label, _, addr = s.partition("|")
        if addr:
            out.append((label.strip(), addr.strip()))
    return out


async def wallet_balances(client: httpx.AsyncClient, rpc_url: str, wallets: list[tuple[str, str]]) -> dict[str, float]:
    out: dict[str, float] = {}
    for label, addr in wallets:
        r = await client.post(rpc_url, json={"jsonrpc": "2.0", "id": 1, "method": "getBalance", "params": [addr]}, timeout=15)
        r.raise_for_status()
        out[addr] = r.json()["result"]["value"] / LAMPORTS
    return out


def balance_moves(prev: dict[str, float], cur: dict[str, float], wallets: list[tuple[str, str]], threshold: float) -> list[dict]:
    labels = {a: lbl for lbl, a in wallets}
    moves = []
    for addr, bal in cur.items():
        if addr in prev:
            d = bal - prev[addr]
            if abs(d) >= threshold:
                moves.append(
                    {
                        "wallet": labels.get(addr, addr),
                        "address": addr,
                        "change_sol": round(d, 2),
                        "balance_sol": round(bal, 2),
                        "direction": "entrée" if d > 0 else "sortie",
                        "note": "Variation de solde observée. Ne prouve aucune intention d'achat ou de vente.",
                    }
                )
    return moves
