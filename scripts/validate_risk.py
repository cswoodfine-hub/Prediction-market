#!/usr/bin/env python3
"""
Risk validation script — run this before ANY trade.

Usage:
  python scripts/validate_risk.py --market "Will X happen?" --platform Kalshi \
      --price 0.45 --estimate 0.55 --edge 0.10 --direction YES

Returns exit code 0 if all checks pass, 1 if any check fails.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import config
from stages.predict import TradeSignal
from stages.risk_execute import validate_risk
from scripts.kelly_size import kelly_size


def main():
    parser = argparse.ArgumentParser(
        description="Validate risk rules before placing a trade"
    )
    parser.add_argument("--market", required=True, help="Market question/name")
    parser.add_argument("--platform", default="Polymarket",
                        choices=["Polymarket", "Kalshi"])
    parser.add_argument("--price", type=float, required=True,
                        help="Current market YES price (0–1)")
    parser.add_argument("--estimate", type=float, required=True,
                        help="Your model's probability estimate (0–1)")
    parser.add_argument("--direction", default="YES", choices=["YES", "NO"])
    parser.add_argument("--confidence", default="medium",
                        choices=["low", "medium", "high"])

    args = parser.parse_args()

    edge = args.estimate - args.price if args.direction == "YES" else (1 - args.estimate) - (1 - args.price)

    # Build a minimal TradeSignal to run through validation
    from datetime import datetime, timezone
    signal = TradeSignal(
        prediction_id="manual",
        market_id="manual",
        market_name=args.market,
        platform=args.platform,
        market_price=args.price,
        model_estimate=args.estimate,
        edge=edge,
        expected_value=(edge / args.price) if args.direction == "YES" and args.price > 0 else 0,
        signal=f"BUY {args.direction}",
        reasoning="Manual validation",
        confidence=args.confidence,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )

    print()
    print("Risk Validation Report")
    print("═" * 45)
    print(f"  Market:    {args.market[:50]}")
    print(f"  Platform:  {args.platform}")
    print(f"  Direction: {args.direction}")
    print(f"  Price:     {args.price:.2f}")
    print(f"  Estimate:  {args.estimate:.2f}")
    print(f"  Edge:      {edge:+.2f}")
    print(f"  Confidence:{args.confidence}")
    print()

    result = validate_risk(signal)

    print("  Risk Checks:")
    check_labels = {
        "edge_ok": f"Edge > {config.MIN_EDGE:.0%}",
        "position_size_ok": f"Position ≤ {config.MAX_SINGLE_POSITION_PCT:.0%} bankroll",
        "total_exposure_ok": f"Total exposure ≤ {config.MAX_TOTAL_EXPOSURE_PCT:.0%} bankroll",
        "concurrent_positions_ok": f"Open positions < {config.MAX_CONCURRENT_POSITIONS}",
        "daily_loss_ok": f"Daily loss < {config.DAILY_LOSS_LIMIT_PCT:.0%} bankroll",
        "drawdown_ok": f"Drawdown < {config.MAX_DRAWDOWN_PCT:.0%}",
        "api_cost_ok": f"API cost < ${config.MAX_DAILY_API_COST_USD:.0f}/day",
        "kill_switch_ok": "No STOP file",
    }
    for key, label in check_labels.items():
        status = "✓" if result.checks.get(key, False) else "✗"
        print(f"    {status}  {label}")

    print()
    if result.passed:
        # Show Kelly sizing
        try:
            kelly = kelly_size(abs(edge), args.price, config.BANKROLL)
            print(f"  ✓ ALL CHECKS PASSED")
            print(f"  Position size: ${result.position_size_usd:.2f}  "
                  f"(Kelly fraction: {result.kelly_fraction_used:.1%})")
        except ValueError:
            print(f"  ✓ ALL CHECKS PASSED — position: ${result.position_size_usd:.2f}")
    else:
        print(f"  ✗ TRADE BLOCKED")
        for failure in result.failures:
            print(f"    → {check_labels.get(failure, failure)}")

    print("═" * 45)

    return 0 if result.passed else 1


if __name__ == "__main__":
    sys.exit(main())
