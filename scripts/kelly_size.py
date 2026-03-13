#!/usr/bin/env python3
"""
Kelly Criterion position sizing calculator.

Usage:
  python scripts/kelly_size.py --edge 0.08 --price 0.45 --bankroll 1000
  python scripts/kelly_size.py --edge 0.06 --price 0.60  # uses BANKROLL from .env
"""

import argparse
import sys
from pathlib import Path

# Allow running from repo root
sys.path.insert(0, str(Path(__file__).parent.parent))

import config


def kelly_size(
    edge: float,
    market_price: float,
    bankroll: float,
    fraction: float = config.KELLY_FRACTION,
) -> dict:
    """
    Calculate Kelly position size for a binary market.

    Args:
        edge: Model estimate minus market price (must be > 0 for YES bet)
        market_price: Current YES price (0–1)
        bankroll: Total available bankroll in dollars
        fraction: Kelly fraction to use (default: 0.25 = quarter-Kelly)

    Returns:
        Dict with full analysis.
    """
    if not (0 < market_price < 1):
        raise ValueError(f"market_price must be between 0 and 1, got {market_price}")
    if edge <= 0:
        raise ValueError(f"edge must be positive, got {edge}")
    if bankroll <= 0:
        raise ValueError(f"bankroll must be positive, got {bankroll}")

    # Full Kelly fraction: f* = edge / (1 - market_price)
    # This is derived from the Kelly formula f* = (bp - q) / b
    # where b = (1/price - 1) = odds, p = estimate, q = 1-p
    full_kelly = edge / (1 - market_price)
    full_kelly = max(0.0, min(1.0, full_kelly))

    quarter_kelly = full_kelly * 0.25
    half_kelly = full_kelly * 0.50
    adjusted_kelly = full_kelly * fraction

    return {
        "edge": edge,
        "market_price": market_price,
        "model_estimate": market_price + edge,
        "bankroll": bankroll,
        "full_kelly_fraction": full_kelly,
        "full_kelly_usd": bankroll * full_kelly,
        "quarter_kelly_fraction": quarter_kelly,
        "quarter_kelly_usd": bankroll * quarter_kelly,
        "half_kelly_fraction": half_kelly,
        "half_kelly_usd": bankroll * half_kelly,
        "recommended_fraction": adjusted_kelly,
        "recommended_usd": bankroll * adjusted_kelly,
        "max_single_position_usd": bankroll * config.MAX_SINGLE_POSITION_PCT,
        "final_position_usd": min(bankroll * adjusted_kelly, bankroll * config.MAX_SINGLE_POSITION_PCT),
    }


def _print_analysis(result: dict) -> None:
    print()
    print("Kelly Position Sizing Analysis")
    print("═" * 40)
    print(f"  Edge:            {result['edge']:+.2%}")
    print(f"  Market Price:    {result['market_price']:.2f}")
    print(f"  Model Estimate:  {result['model_estimate']:.2f}")
    print(f"  Bankroll:        ${result['bankroll']:,.2f}")
    print()
    print("  Full Kelly:      {:.1%}  (${:.2f})".format(
        result['full_kelly_fraction'], result['full_kelly_usd']))
    print("  Half Kelly:      {:.1%}  (${:.2f})".format(
        result['half_kelly_fraction'], result['half_kelly_usd']))
    print("  Quarter Kelly:   {:.1%}  (${:.2f})  ← recommended for retail".format(
        result['quarter_kelly_fraction'], result['quarter_kelly_usd']))
    print()
    print(f"  Single position cap ({config.MAX_SINGLE_POSITION_PCT:.0%}):  ${result['max_single_position_usd']:.2f}")
    print()
    print(f"  ✓ FINAL POSITION SIZE:  ${result['final_position_usd']:.2f}")
    print()
    if result['full_kelly_fraction'] > 0.20:
        print("  ⚠ Full Kelly is high (>20%). Quarter-Kelly significantly reduces ruin risk.")
    print("═" * 40)


def main():
    parser = argparse.ArgumentParser(
        description="Kelly Criterion position sizing for prediction markets"
    )
    parser.add_argument("--edge", type=float, required=True,
                        help="Edge = model_estimate - market_price (e.g. 0.08)")
    parser.add_argument("--price", type=float, required=True,
                        help="Current market YES price (0–1, e.g. 0.45)")
    parser.add_argument("--bankroll", type=float, default=config.BANKROLL,
                        help=f"Bankroll in USD (default: ${config.BANKROLL:.2f} from .env)")
    parser.add_argument("--fraction", type=float, default=config.KELLY_FRACTION,
                        help=f"Kelly fraction (default: {config.KELLY_FRACTION} = quarter-Kelly)")

    args = parser.parse_args()

    try:
        result = kelly_size(
            edge=args.edge,
            market_price=args.price,
            bankroll=args.bankroll,
            fraction=args.fraction,
        )
        _print_analysis(result)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
