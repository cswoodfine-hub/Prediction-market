# Key Formulas

## Kelly Criterion

Full Kelly fraction for a binary bet:

```
f* = (b×p - q) / b

where:
  b = net odds = (1/price - 1)
  p = your probability estimate
  q = 1 - p

Simplified for prediction markets:
  f* = (estimate - price) / (1 - price)   [for YES bets]
  f* = ((1-estimate) - (1-price)) / price  [for NO bets]
```

**Use quarter-Kelly: `position = bankroll × f* × 0.25`**

Why quarter-Kelly?
- Full Kelly maximizes long-run growth but has ~30% chance of halving your bankroll
- Quarter-Kelly gives ~75% of full-Kelly growth at much lower volatility
- Professional traders typically use 10-25% of full Kelly

---

## Expected Value

```
EV (per dollar at risk) = edge / market_price

where:
  edge = model_estimate - market_price   [for YES bets]

Example:
  market_price = 0.40, estimate = 0.50
  edge = 0.10
  EV = 0.10 / 0.40 = +25% per dollar risked
```

---

## Brier Score

Measures calibration of probability estimates:

```
BS = (1/N) × Σ(p_i - o_i)²

where:
  p_i = predicted probability (0–1)
  o_i = actual outcome (0 or 1)
  N   = number of predictions
```

| Score | Interpretation |
|-------|---------------|
| 0.00 | Perfect calibration |
| 0.25 | No better than random |
| >0.25 | Worse than random |

**Target: BS < 0.20 (well-calibrated)**

---

## Sharpe Ratio

```
Sharpe = (mean_return - risk_free_rate) / std_return

For daily PnL:
  mean_return = average daily PnL / bankroll
  std_return  = standard deviation of daily PnL / bankroll
```

**Target: Sharpe > 2.0 on weekly basis**

---

## Profit Factor

```
PF = gross_wins / gross_losses

PF > 1.0 = profitable
PF > 1.5 = target
PF > 2.0 = excellent
```

---

## Maximum Drawdown

```
MDD = (peak_bankroll - trough_bankroll) / peak_bankroll
```

**Warning threshold: MDD > 8%** (triggers trading halt in config.py)

---

## Position Limits

```
Max single position = bankroll × 0.05   (5%)
Max total exposure  = bankroll × 0.40   (40%)
```

These prevent ruin even if several positions go to zero simultaneously.
