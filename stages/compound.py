"""
Stage 5: COMPOUND — Learn From Every Trade

After each trade resolves, records the outcome, classifies losses, updates
the failure log, and tracks calibration via Brier score.
Also generates weekly performance reviews.
"""

from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

import config
from stages.risk_execute import ExecutedTrade, _load_trades

logger = logging.getLogger(__name__)

_CALIBRATION_FILE = config.DATA_DIR / "calibration.json"
_FAILURE_LOG = config.REFERENCES_DIR / "failure_log.md"


# ── Brier score ───────────────────────────────────────────────────────────────

def brier_score(predictions: list[tuple[float, int]]) -> float:
    """
    Brier score = mean((p - o)^2) where o ∈ {0, 1}.
    Lower is better. Perfect = 0, random = 0.25.
    """
    if not predictions:
        return float("nan")
    return sum((p - o) ** 2 for p, o in predictions) / len(predictions)


# ── Loss classification ───────────────────────────────────────────────────────

def classify_loss(
    was_correct: bool,
    entry_price: float,
    exit_price: Optional[float],
    model_estimate: float,
) -> str:
    if was_correct:
        return "win"
    edge_at_entry = abs(model_estimate - entry_price)
    if edge_at_entry < config.MIN_EDGE * 0.5:
        return "bad_prediction"
    if exit_price and abs(exit_price - entry_price) > 0.10:
        return "external_shock"
    if exit_price and exit_price < entry_price and model_estimate > entry_price:
        return "bad_timing"
    return "bad_execution"


# ── Record outcome ────────────────────────────────────────────────────────────

def record_outcome(
    trade_id: str,
    resolved_yes: bool,
    exit_price: float,
    model_estimate: float,
) -> Optional[ExecutedTrade]:
    """
    Mark a trade as resolved, compute PnL, update calibration.
    Returns updated trade dict or None if not found.
    """
    trades = _load_trades()
    updated = None

    for t in trades:
        if t.get("trade_id") != trade_id:
            continue

        direction = t.get("direction", "YES")
        entry_price = float(t.get("entry_price", 0))
        size = float(t.get("position_size_usd", 0))

        # PnL calculation for binary contracts
        if direction == "YES":
            pnl = size * ((exit_price / entry_price) - 1) if entry_price > 0 else 0
        else:
            pnl = size * (((1 - exit_price) / (1 - entry_price)) - 1) if entry_price < 1 else 0

        was_correct = (direction == "YES" and resolved_yes) or (direction == "NO" and not resolved_yes)
        loss_type = classify_loss(was_correct, entry_price, exit_price, model_estimate)

        t["outcome"] = "win" if was_correct else "loss"
        t["exit_price"] = exit_price
        t["pnl"] = round(pnl, 4)
        t["loss_classification"] = loss_type
        updated = t
        break

    if updated:
        config.DATA_DIR.mkdir(exist_ok=True)
        (config.DATA_DIR / "trades.json").write_text(json.dumps(trades, indent=2))
        _update_calibration(model_estimate, int(resolved_yes))
        if updated["outcome"] == "loss":
            _append_failure_log(updated)
        logger.info(
            "Outcome recorded: trade=%s outcome=%s pnl=$%.2f",
            trade_id,
            updated["outcome"],
            updated.get("pnl", 0),
        )

    return updated


# ── Calibration ───────────────────────────────────────────────────────────────

def _update_calibration(model_estimate: float, outcome: int) -> None:
    """Add a data point to the calibration tracking file."""
    data: list[dict] = []
    if _CALIBRATION_FILE.exists():
        try:
            data = json.loads(_CALIBRATION_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            data = []

    data.append({
        "estimate": model_estimate,
        "outcome": outcome,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })
    _CALIBRATION_FILE.write_text(json.dumps(data, indent=2))


def current_brier_score() -> float:
    """Compute current Brier score from all logged predictions."""
    if not _CALIBRATION_FILE.exists():
        return float("nan")
    try:
        data = json.loads(_CALIBRATION_FILE.read_text())
        pairs = [(d["estimate"], d["outcome"]) for d in data]
        return brier_score(pairs)
    except Exception:
        return float("nan")


# ── Failure log ───────────────────────────────────────────────────────────────

def _append_failure_log(trade: dict) -> None:
    """Append a loss entry to references/failure_log.md."""
    config.REFERENCES_DIR.mkdir(exist_ok=True)
    entry = (
        f"\n## {datetime.now(timezone.utc).strftime('%Y-%m-%d')} — {trade.get('market_name', 'Unknown')}\n"
        f"- **Platform:** {trade.get('platform', '?')}\n"
        f"- **Direction:** {trade.get('direction', '?')}\n"
        f"- **Entry:** {trade.get('entry_price', '?'):.2f}  |  **Exit:** {trade.get('exit_price', '?')}\n"
        f"- **PnL:** ${trade.get('pnl', 0):.2f}\n"
        f"- **Loss type:** {trade.get('loss_classification', 'unknown')}\n"
        f"- **Lesson:** *(fill in manually after review)*\n"
    )

    existing = _FAILURE_LOG.read_text() if _FAILURE_LOG.exists() else "# Failure Log\n"
    _FAILURE_LOG.write_text(existing + entry)


# ── Weekly review ─────────────────────────────────────────────────────────────

@dataclass
class WeeklyReview:
    total_trades: int
    wins: int
    losses: int
    win_rate: float
    total_pnl: float
    max_drawdown: float
    brier_score: float
    profit_factor: float

    def to_report(self) -> str:
        lines = [
            "═══════════════════════════════",
            "       WEEKLY REVIEW",
            "═══════════════════════════════",
            f"Trades:       {self.total_trades}",
            f"Win Rate:     {self.win_rate:.1%}  (target: >60%)",
            f"Total PnL:    ${self.total_pnl:+.2f}",
            f"Max Drawdown: {self.max_drawdown:.1%}  (warn: >5%)",
            f"Profit Factor:{self.profit_factor:.2f}  (target: >1.5)",
            f"Brier Score:  {self.brier_score:.4f}  (target: <0.25)",
            "═══════════════════════════════",
        ]
        return "\n".join(lines)


def weekly_review() -> WeeklyReview:
    """Generate weekly performance metrics from trade history."""
    from datetime import timedelta
    trades = _load_trades()
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    week_trades = [t for t in trades if t.get("timestamp", "") >= week_ago]

    wins = [t for t in week_trades if t.get("outcome") == "win"]
    losses = [t for t in week_trades if t.get("outcome") == "loss"]
    total = len(wins) + len(losses)

    win_pnl = sum(t.get("pnl", 0) or 0 for t in wins)
    loss_pnl = abs(sum(t.get("pnl", 0) or 0 for t in losses))
    profit_factor = win_pnl / loss_pnl if loss_pnl > 0 else float("inf")

    # Max drawdown over the week
    running = 0.0
    peak = 0.0
    max_dd = 0.0
    for t in sorted(week_trades, key=lambda x: x.get("timestamp", "")):
        running += t.get("pnl", 0) or 0
        peak = max(peak, running)
        dd = (peak - running) / (config.BANKROLL + peak) if (config.BANKROLL + peak) > 0 else 0
        max_dd = max(max_dd, dd)

    return WeeklyReview(
        total_trades=total,
        wins=len(wins),
        losses=len(losses),
        win_rate=len(wins) / total if total > 0 else 0.0,
        total_pnl=win_pnl - loss_pnl,
        max_drawdown=max_dd,
        brier_score=current_brier_score(),
        profit_factor=profit_factor,
    )


def run() -> WeeklyReview:
    """Run Stage 5: generate and print the weekly review."""
    logger.info("Stage 5: COMPOUND — weekly review")
    review = weekly_review()
    print(review.to_report())
    return review
