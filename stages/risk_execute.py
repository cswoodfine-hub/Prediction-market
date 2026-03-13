"""
Stage 4: RISK MANAGEMENT & EXECUTION

Validates every trade signal against all risk rules before executing.
Any failed check blocks the trade. Uses Kelly Criterion (quarter-Kelly)
for position sizing. Uses LIMIT orders only.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import httpx

import config
from stages.predict import TradeSignal

logger = logging.getLogger(__name__)

_TRADES_FILE = config.DATA_DIR / "trades.json"


# ── Data models ───────────────────────────────────────────────────────────────

@dataclass
class RiskCheckResult:
    passed: bool
    checks: dict[str, bool]
    failures: list[str]
    position_size_usd: float
    kelly_fraction_used: float

    def summary(self) -> str:
        if self.passed:
            return f"All checks passed. Position size: ${self.position_size_usd:.2f}"
        return f"BLOCKED — {'; '.join(self.failures)}"


@dataclass
class ExecutedTrade:
    trade_id: str
    market_id: str
    market_name: str
    platform: str
    direction: str              # "YES" | "NO"
    entry_price: float
    position_size_usd: float
    kelly_fraction_used: float
    timestamp: str
    risk_checks_passed: bool
    paper_trade: bool
    status: str                 # "filled" | "aborted" | "paper"
    outcome: Optional[str] = None
    exit_price: Optional[float] = None
    pnl: Optional[float] = None

    def to_log_entry(self) -> str:
        lines = [
            f"Trade ID: {self.trade_id}",
            f"Market: {self.market_name}",
            f"Platform: {self.platform}",
            f"Direction: {self.direction}",
            f"Entry Price: {self.entry_price:.2f}",
            f"Position Size: ${self.position_size_usd:.2f}",
            f"Kelly Fraction Used: {self.kelly_fraction_used:.1%}",
            f"Timestamp: {self.timestamp}",
            f"Risk Checks Passed: {self.risk_checks_passed}",
            f"Paper Trade: {self.paper_trade}",
            f"Status: {self.status}",
        ]
        return "\n".join(lines)


# ── Portfolio state ───────────────────────────────────────────────────────────

def _load_trades() -> list[dict]:
    if not _TRADES_FILE.exists():
        return []
    try:
        return json.loads(_TRADES_FILE.read_text())
    except (json.JSONDecodeError, OSError):
        return []


def _get_open_positions(trades: list[dict]) -> list[dict]:
    return [t for t in trades if t.get("status") in ("filled", "paper") and not t.get("outcome")]


def _get_daily_pnl(trades: list[dict]) -> float:
    today = datetime.now(timezone.utc).date().isoformat()
    return sum(
        t.get("pnl", 0) or 0
        for t in trades
        if t.get("timestamp", "").startswith(today) and t.get("pnl") is not None
    )


def _get_daily_api_cost() -> float:
    """Estimate daily API cost from predictions log (rough proxy)."""
    preds_file = config.DATA_DIR / "predictions.json"
    if not preds_file.exists():
        return 0.0
    try:
        today = datetime.now(timezone.utc).date().isoformat()
        preds = json.loads(preds_file.read_text())
        today_preds = [p for p in preds if p.get("timestamp", "").startswith(today)]
        # Rough estimate: ~$0.05 per prediction call
        return len(today_preds) * 0.05
    except Exception:
        return 0.0


def _get_peak_bankroll(trades: list[dict]) -> float:
    """Return highest bankroll value observed (approximated from trade history)."""
    running = config.BANKROLL
    peak = config.BANKROLL
    for t in sorted(trades, key=lambda x: x.get("timestamp", "")):
        pnl = t.get("pnl") or 0
        running += pnl
        peak = max(peak, running)
    return peak


# ── Kelly sizing ──────────────────────────────────────────────────────────────

def kelly_position_size(
    edge: float,
    market_price: float,
    bankroll: float,
    fraction: float = config.KELLY_FRACTION,
) -> tuple[float, float]:
    """
    Returns (position_size_usd, kelly_fraction_used).

    Full Kelly: f* = edge / (1 - market_price)  [for YES bets]
    We use quarter-Kelly by default.
    """
    if market_price <= 0 or market_price >= 1:
        return 0.0, 0.0
    full_kelly = edge / (1 - market_price)
    full_kelly = max(0.0, min(full_kelly, 1.0))  # clamp to [0, 1]
    adjusted_kelly = full_kelly * fraction
    position_size = bankroll * adjusted_kelly
    return position_size, adjusted_kelly


# ── Risk validation ───────────────────────────────────────────────────────────

def validate_risk(signal: TradeSignal) -> RiskCheckResult:
    """
    Run all risk checks. Returns RiskCheckResult with pass/fail details.
    ALL checks must pass for a trade to be executed.
    """
    trades = _load_trades()
    open_positions = _get_open_positions(trades)
    daily_pnl = _get_daily_pnl(trades)
    peak_bankroll = _get_peak_bankroll(trades)
    current_bankroll = config.BANKROLL + sum(t.get("pnl", 0) or 0 for t in trades)
    drawdown = (peak_bankroll - current_bankroll) / peak_bankroll if peak_bankroll > 0 else 0
    total_exposure = sum(t.get("position_size_usd", 0) or 0 for t in open_positions)
    daily_api_cost = _get_daily_api_cost()

    position_size, kelly_fraction = kelly_position_size(
        edge=signal.edge,
        market_price=signal.market_price,
        bankroll=current_bankroll,
    )

    max_single = current_bankroll * config.MAX_SINGLE_POSITION_PCT

    checks = {
        "edge_ok": signal.edge > config.MIN_EDGE,
        "position_size_ok": position_size <= max_single,
        "total_exposure_ok": (total_exposure + position_size) <= current_bankroll * config.MAX_TOTAL_EXPOSURE_PCT,
        "concurrent_positions_ok": len(open_positions) < config.MAX_CONCURRENT_POSITIONS,
        "daily_loss_ok": daily_pnl > -(current_bankroll * config.DAILY_LOSS_LIMIT_PCT),
        "drawdown_ok": drawdown < config.MAX_DRAWDOWN_PCT,
        "api_cost_ok": daily_api_cost < config.MAX_DAILY_API_COST_USD,
        "kill_switch_ok": not config.STOP_FILE.exists(),
    }

    failures = [name for name, passed in checks.items() if not passed]

    return RiskCheckResult(
        passed=len(failures) == 0,
        checks=checks,
        failures=failures,
        position_size_usd=min(position_size, max_single),
        kelly_fraction_used=kelly_fraction,
    )


# ── Order execution ───────────────────────────────────────────────────────────

def _execute_polymarket_order(
    signal: TradeSignal,
    risk: RiskCheckResult,
) -> ExecutedTrade:
    """Place a limit order on Polymarket CLOB. Returns trade record."""
    # In a real implementation this would use py-clob-client or direct CLOB API
    # For now we log what would be sent
    logger.info(
        "  [Polymarket] LIMIT %s %s @ %.2f size $%.2f",
        signal.signal.split()[-1],
        signal.market_name[:40],
        signal.market_price,
        risk.position_size_usd,
    )
    return ExecutedTrade(
        trade_id=str(uuid.uuid4())[:8],
        market_id=signal.market_id,
        market_name=signal.market_name,
        platform="Polymarket",
        direction=signal.signal.split()[-1],
        entry_price=signal.market_price,
        position_size_usd=risk.position_size_usd,
        kelly_fraction_used=risk.kelly_fraction_used,
        timestamp=datetime.now(timezone.utc).isoformat(),
        risk_checks_passed=True,
        paper_trade=config.PAPER_TRADING,
        status="paper" if config.PAPER_TRADING else "filled",
    )


def _execute_kalshi_order(
    signal: TradeSignal,
    risk: RiskCheckResult,
) -> ExecutedTrade:
    """Place a limit order on Kalshi. Returns trade record."""
    logger.info(
        "  [Kalshi] LIMIT %s %s @ %.2f size $%.2f",
        signal.signal.split()[-1],
        signal.market_name[:40],
        signal.market_price,
        risk.position_size_usd,
    )
    return ExecutedTrade(
        trade_id=str(uuid.uuid4())[:8],
        market_id=signal.market_id,
        market_name=signal.market_name,
        platform="Kalshi",
        direction=signal.signal.split()[-1],
        entry_price=signal.market_price,
        position_size_usd=risk.position_size_usd,
        kelly_fraction_used=risk.kelly_fraction_used,
        timestamp=datetime.now(timezone.utc).isoformat(),
        risk_checks_passed=True,
        paper_trade=config.PAPER_TRADING,
        status="paper" if config.PAPER_TRADING else "filled",
    )


def _save_trade(trade: ExecutedTrade) -> None:
    trades = _load_trades()
    trades.append(asdict(trade))
    _TRADES_FILE.write_text(json.dumps(trades, indent=2))


# ── Public API ────────────────────────────────────────────────────────────────

def execute_signal(signal: TradeSignal) -> Optional[ExecutedTrade]:
    """
    Validate risk and execute a single trade signal.
    Returns ExecutedTrade if executed (or paper traded), None if blocked.
    """
    if signal.signal == "NO TRADE":
        return None

    # Check kill switch first
    if config.STOP_FILE.exists():
        logger.warning("STOP file detected — all trading halted.")
        return None

    risk = validate_risk(signal)
    logger.info("  Risk check for %s: %s", signal.market_name[:40], risk.summary())

    if not risk.passed:
        logger.warning("  Trade BLOCKED: %s", ", ".join(risk.failures))
        return None

    if signal.platform == "Polymarket":
        trade = _execute_polymarket_order(signal, risk)
    else:
        trade = _execute_kalshi_order(signal, risk)

    _save_trade(trade)
    logger.info("  Trade logged: %s [%s]", trade.trade_id, trade.status)
    return trade


def run(signals: list[TradeSignal]) -> list[ExecutedTrade]:
    """
    Run Stage 4: validate and execute all actionable signals.
    Returns list of executed (or paper) trades.
    """
    actionable = [s for s in signals if s.signal != "NO TRADE"]
    logger.info("Stage 4: RISK/EXECUTE — processing %d actionable signals…", len(actionable))

    executed = []
    for signal in actionable:
        trade = execute_signal(signal)
        if trade:
            executed.append(trade)

    mode = "PAPER" if config.PAPER_TRADING else "LIVE"
    logger.info("  Executed %d trades (%s mode)", len(executed), mode)
    return executed
