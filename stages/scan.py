"""
Stage 1: SCAN — Find Tradeable Markets

Connects to Polymarket and Kalshi APIs, filters markets by volume/liquidity/
time-to-expiry, flags anomalies, and returns a ranked shortlist.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import httpx

import config

logger = logging.getLogger(__name__)


# ── Data models ───────────────────────────────────────────────────────────────

@dataclass
class Market:
    id: str
    name: str
    platform: str                 # "Polymarket" | "Kalshi"
    yes_price: float              # 0–1
    no_price: float               # 0–1
    volume_24h: float
    expiry: datetime
    spread: float                 # ask - bid (in price units, 0–1)
    anomalies: list[str] = field(default_factory=list)
    opportunity_score: float = 0.0

    @property
    def days_to_expiry(self) -> float:
        delta = self.expiry - datetime.now(timezone.utc)
        return delta.total_seconds() / 86400

    def to_report(self) -> str:
        lines = [
            f"Market: {self.name}",
            f"Platform: {self.platform}",
            f"Current Price: Yes={self.yes_price:.2f} / No={self.no_price:.2f}",
            f"Volume (24h): {self.volume_24h:,.0f}",
            f"Expiry: {self.expiry.strftime('%Y-%m-%d')} ({self.days_to_expiry:.1f}d)",
            f"Anomalies: {', '.join(self.anomalies) if self.anomalies else 'none'}",
            f"Opportunity Score: {self.opportunity_score:.1f}",
        ]
        return "\n".join(lines)


# ── Polymarket ────────────────────────────────────────────────────────────────

def _fetch_polymarket_markets(client: httpx.Client) -> list[Market]:
    """Pull active markets from Polymarket CLOB API."""
    markets: list[Market] = []
    try:
        resp = client.get(
            f"{config.POLYMARKET_CLOB_URL}/markets",
            params={"active": "true", "closed": "false", "limit": 500},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        raw_markets = data.get("data", data) if isinstance(data, dict) else data

        for m in raw_markets:
            try:
                markets.append(_parse_polymarket(m))
            except Exception as e:
                logger.debug("Skipping malformed Polymarket market: %s", e)
    except httpx.HTTPError as e:
        logger.warning("Polymarket API error: %s", e)
    return markets


def _parse_polymarket(m: dict) -> Market:
    tokens = m.get("tokens", [])
    yes_token = next((t for t in tokens if t.get("outcome") == "Yes"), tokens[0] if tokens else {})
    no_token = next((t for t in tokens if t.get("outcome") == "No"), tokens[1] if len(tokens) > 1 else {})

    yes_price = float(yes_token.get("price", 0.5))
    no_price = float(no_token.get("price", 0.5))

    raw_expiry = m.get("end_date_iso") or m.get("endDateIso") or ""
    try:
        expiry = datetime.fromisoformat(raw_expiry.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        expiry = datetime.now(timezone.utc).replace(hour=23, minute=59)

    return Market(
        id=str(m.get("condition_id") or m.get("id", "")),
        name=m.get("question", m.get("title", "Unknown")),
        platform="Polymarket",
        yes_price=yes_price,
        no_price=no_price,
        volume_24h=float(m.get("volumeNum", m.get("volume", 0)) or 0),
        expiry=expiry,
        spread=abs(yes_price + no_price - 1.0),
    )


# ── Kalshi ────────────────────────────────────────────────────────────────────

def _fetch_kalshi_markets(client: httpx.Client) -> list[Market]:
    """Pull active markets from Kalshi API."""
    markets: list[Market] = []
    headers = {}
    if config.KALSHI_API_KEY:
        headers["Authorization"] = f"Token {config.KALSHI_API_KEY}"

    try:
        resp = client.get(
            f"{config.KALSHI_BASE_URL}/markets",
            params={"status": "open", "limit": 200},
            headers=headers,
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        raw_markets = data.get("markets", [])

        for m in raw_markets:
            try:
                markets.append(_parse_kalshi(m))
            except Exception as e:
                logger.debug("Skipping malformed Kalshi market: %s", e)
    except httpx.HTTPError as e:
        logger.warning("Kalshi API error: %s", e)
    return markets


def _parse_kalshi(m: dict) -> Market:
    yes_price = float(m.get("yes_ask", m.get("yes_bid", 50))) / 100
    no_price = float(m.get("no_ask", m.get("no_bid", 50))) / 100
    yes_bid = float(m.get("yes_bid", yes_price * 100 - 2)) / 100
    spread = yes_price - yes_bid

    raw_expiry = m.get("close_time") or m.get("expiration_time") or ""
    try:
        expiry = datetime.fromisoformat(raw_expiry.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        expiry = datetime.now(timezone.utc).replace(hour=23, minute=59)

    return Market(
        id=str(m.get("ticker") or m.get("id", "")),
        name=m.get("title", "Unknown"),
        platform="Kalshi",
        yes_price=yes_price,
        no_price=no_price,
        volume_24h=float(m.get("volume_24h", m.get("volume", 0)) or 0),
        expiry=expiry,
        spread=max(spread, 0),
    )


# ── Filters ───────────────────────────────────────────────────────────────────

def _apply_filters(markets: list[Market]) -> list[Market]:
    """Remove markets that don't meet minimum criteria."""
    filtered = []
    for m in markets:
        if m.volume_24h < config.MIN_VOLUME_24H:
            continue
        if m.days_to_expiry > config.MAX_DAYS_TO_EXPIRY or m.days_to_expiry < 0:
            continue
        if m.spread > config.MAX_SPREAD_CENTS / 100:
            continue
        filtered.append(m)
    return filtered


def _flag_anomalies(markets: list[Market]) -> None:
    """Add anomaly flags in-place. (Real impl would compare vs historical data.)"""
    for m in markets:
        if m.spread > config.MAX_SPREAD_CENTS / 100:
            m.anomalies.append("wide_spread")
        # Price near extreme values can signal opportunity
        if m.yes_price < 0.05 or m.yes_price > 0.95:
            m.anomalies.append("extreme_price")
        # High volume relative to liquidity
        if m.volume_24h > 10_000:
            m.anomalies.append("high_volume")


def _score_markets(markets: list[Market]) -> None:
    """Compute opportunity_score = anomaly_count × log(volume). In-place."""
    import math
    for m in markets:
        anomaly_count = len(m.anomalies) + 1  # +1 so non-zero
        m.opportunity_score = anomaly_count * math.log1p(m.volume_24h)


# ── Public API ────────────────────────────────────────────────────────────────

def run() -> list[Market]:
    """
    Run Stage 1: fetch markets from all platforms, filter, flag, rank.
    Returns a sorted list of Market objects (highest score first).
    """
    logger.info("Stage 1: SCAN — fetching markets…")

    all_markets: list[Market] = []
    with httpx.Client() as client:
        all_markets.extend(_fetch_polymarket_markets(client))
        all_markets.extend(_fetch_kalshi_markets(client))

    logger.info("  Fetched %d total markets", len(all_markets))

    filtered = _apply_filters(all_markets)
    logger.info("  %d markets passed filters", len(filtered))

    _flag_anomalies(filtered)
    _score_markets(filtered)

    ranked = sorted(filtered, key=lambda m: m.opportunity_score, reverse=True)

    logger.info("  Top market: %s (score=%.1f)", ranked[0].name if ranked else "—", ranked[0].opportunity_score if ranked else 0)
    return ranked
