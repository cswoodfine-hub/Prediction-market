#!/usr/bin/env python3
"""
Prediction Market Trading Bot
SCAN → RESEARCH → PREDICT → RISK/EXECUTE → COMPOUND

⚠️  WARNING: This bot can place real orders with real money.
    Always start in paper trading mode (PAPER_TRADING=true in .env).
    Only trade funds you can afford to lose.

Usage:
  python bot.py                  # Run full pipeline once
  python bot.py --stage scan     # Run only the scan stage
  python bot.py --stage research # Run scan + research
  python bot.py --stage predict  # Run scan + research + predict
  python bot.py --stage execute  # Run full pipeline
  python bot.py --review         # Print weekly performance review
  python bot.py --outcome TRADE_ID --resolved yes --exit 0.95  # Record outcome
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# Ensure data and references dirs exist before importing stages
_ROOT = Path(__file__).parent
(_ROOT / "data").mkdir(exist_ok=True)
(_ROOT / "references").mkdir(exist_ok=True)

import config

# ── Logging setup ─────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


# ── Startup checks ────────────────────────────────────────────────────────────

def _check_env() -> bool:
    """Warn about missing environment variables."""
    ok = True
    if not config.ANTHROPIC_API_KEY:
        logger.error("ANTHROPIC_API_KEY is not set. Stages 2 and 3 will fail.")
        ok = False
    if config.PAPER_TRADING:
        logger.info("Paper trading mode ON — no real orders will be placed.")
    else:
        logger.warning("⚠ LIVE trading mode — real orders will be placed!")
    if config.STOP_FILE.exists():
        logger.error("STOP file exists at %s — trading halted. Delete it to resume.", config.STOP_FILE)
    return ok


# ── Pipeline ──────────────────────────────────────────────────────────────────

def run_pipeline(stop_after: str = "execute", max_markets: int = 10) -> dict:
    """
    Run the full pipeline up to the specified stage.

    stop_after: "scan" | "research" | "predict" | "execute"
    """
    results: dict = {}

    # Stage 1: SCAN
    from stages import scan
    markets = scan.run()
    results["markets"] = markets
    logger.info("Scan complete: %d tradeable markets found", len(markets))

    if stop_after == "scan" or not markets:
        _print_scan_summary(markets[:5])
        return results

    # Stage 2: RESEARCH
    from stages import research
    briefs = research.run(markets, max_markets=max_markets)
    results["briefs"] = briefs

    if stop_after == "research" or not briefs:
        _print_research_summary(briefs)
        return results

    # Stage 3: PREDICT
    from stages import predict
    signals = predict.run(briefs)
    results["signals"] = signals

    if stop_after == "predict" or not signals:
        _print_signal_summary(signals)
        return results

    # Stage 4: RISK / EXECUTE
    from stages import risk_execute
    trades = risk_execute.run(signals)
    results["trades"] = trades
    _print_execution_summary(trades)

    return results


# ── Pretty printers ───────────────────────────────────────────────────────────

def _print_scan_summary(markets) -> None:
    print("\n── Top Markets ──────────────────────────────────────")
    for m in markets:
        print(m.to_report())
        print()


def _print_research_summary(briefs) -> None:
    print("\n── Research Briefs ──────────────────────────────────")
    for b in briefs:
        print(b.to_report())
        print()


def _print_signal_summary(signals) -> None:
    actionable = [s for s in signals if s.signal != "NO TRADE"]
    print(f"\n── Trade Signals ({len(actionable)} actionable of {len(signals)}) ─────────────────")
    for s in signals:
        marker = "▶" if s.signal != "NO TRADE" else "·"
        print(f"  {marker} {s.signal:10s}  edge={s.edge:+.2f}  {s.market_name[:50]}")


def _print_execution_summary(trades) -> None:
    if not trades:
        print("\n── No trades executed this cycle ────────────────────")
        return
    mode = "PAPER" if config.PAPER_TRADING else "LIVE"
    print(f"\n── Executed Trades ({mode} MODE) ────────────────────")
    for t in trades:
        print(t.to_log_entry())
        print()


# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Prediction Market Trading Bot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--stage",
        choices=["scan", "research", "predict", "execute"],
        default="execute",
        help="Stop after this stage (default: execute = full pipeline)",
    )
    parser.add_argument(
        "--max-markets", type=int, default=10,
        help="Max markets to research (default: 10)",
    )
    parser.add_argument(
        "--review", action="store_true",
        help="Print weekly performance review",
    )
    parser.add_argument(
        "--outcome", metavar="TRADE_ID",
        help="Record an outcome for a resolved trade",
    )
    parser.add_argument(
        "--resolved", choices=["yes", "no"],
        help="How the market resolved (use with --outcome)",
    )
    parser.add_argument(
        "--exit-price", type=float,
        help="Exit / settlement price (use with --outcome)",
    )
    parser.add_argument(
        "--estimate", type=float,
        help="Original model estimate (use with --outcome for calibration)",
    )

    args = parser.parse_args()

    print()
    print("  Prediction Market Bot")
    print("  ─────────────────────────────────────────")
    print(f"  Time:    {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print(f"  Mode:    {'PAPER' if config.PAPER_TRADING else '⚠ LIVE'}")
    print(f"  Bankroll: ${config.BANKROLL:,.2f}")
    print()

    # Weekly review mode
    if args.review:
        from stages.compound import run as compound_run
        compound_run()
        return

    # Record outcome mode
    if args.outcome:
        if not args.resolved:
            print("Error: --resolved (yes/no) is required with --outcome", file=sys.stderr)
            sys.exit(1)
        from stages.compound import record_outcome
        exit_price = args.exit_price or (1.0 if args.resolved == "yes" else 0.0)
        estimate = args.estimate or 0.5
        result = record_outcome(args.outcome, args.resolved == "yes", exit_price, estimate)
        if result:
            print(f"Outcome recorded for trade {args.outcome}: {result.get('outcome')} PnL=${result.get('pnl', 0):.2f}")
        else:
            print(f"Trade ID '{args.outcome}' not found.")
        return

    # Check environment
    _check_env()

    # Run pipeline
    run_pipeline(stop_after=args.stage, max_markets=args.max_markets)


if __name__ == "__main__":
    main()
