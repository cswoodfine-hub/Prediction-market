# Failure Log

Read this before every scan cycle. Past mistakes inform future decisions.

## Common failure patterns

### Calibration drift
**Symptom:** Your 70% predictions are only right 50% of the time.
**Cause:** Overconfidence, anchoring to market price, ignoring base rates.
**Fix:** Reduce position sizes by 50%, review last 20 predictions carefully.

### Liquidity trap
**Symptom:** Can't exit a position because volume dried up.
**Cause:** Entered a market with thin orderbook.
**Fix:** Always check orderbook depth before entering. Min 200 contracts in 24h.

### API downtime
**Symptom:** Platform goes offline with open positions.
**Cause:** Maintenance windows, DDoS, technical issues.
**Fix:** Build reconnection logic. Don't leave orphaned orders. Set GTC → GTD.

### Overfitting to recency
**Symptom:** Strategy works in backtests but fails in new periods.
**Cause:** Trained on a regime that no longer exists.
**Fix:** Test on out-of-sample data. Track Brier score over rolling windows.

### News sentiment lag
**Symptom:** News says bullish but the event already resolved before you noticed.
**Cause:** Using stale information.
**Fix:** Check market expiry first. If resolves in < 24h, be very cautious.

### Runaway API costs
**Symptom:** Token spending spikes overnight.
**Cause:** Loop bug, overly long prompts, too many markets researched.
**Fix:** The $50/day cap in Stage 4 protects against this. Also log costs.

---

*New failures are appended automatically by Stage 5.*
