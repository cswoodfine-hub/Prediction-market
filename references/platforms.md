# Platform API Reference

## Polymarket

**Type:** Decentralized prediction market (Polygon blockchain)

### CLOB API

| Endpoint | URL |
|----------|-----|
| Base URL | `https://clob.polymarket.com` |
| Markets  | `GET /markets?active=true&closed=false&limit=500` |
| Orderbook | `GET /book?token_id={token_id}` |
| Trades   | `GET /trades?market={condition_id}` |
| Place order | `POST /order` |

### Auth

Polymarket uses L2 signatures (EIP-712). You need:
- A Polygon wallet with USDC
- `POLYMARKET_PRIVATE_KEY` to sign orders
- `POLYMARKET_API_KEY`, `POLYMARKET_API_SECRET`, `POLYMARKET_API_PASSPHRASE`

### Key concepts
- Markets are binary (YES/NO tokens)
- Prices are in USDC (0–1 scale)
- Minimum order: ~$1
- No KYC for most markets

### Python client
```bash
pip install py-clob-client
```

---

## Kalshi

**Type:** Regulated US prediction market (CFTC-licensed)

### REST API

| Endpoint | URL |
|----------|-----|
| Demo base | `https://demo-api.kalshi.co/trade-api/v2` |
| Prod base | `https://trading-api.kalshi.com/trade-api/v2` |
| Markets | `GET /markets?status=open&limit=200` |
| Orderbook | `GET /markets/{ticker}/orderbook` |
| Create order | `POST /portfolio/orders` |
| Get positions | `GET /portfolio/positions` |

### Auth

```
Authorization: Token {KALSHI_API_KEY}
```

Or use email/password login to get a session token.

### Key concepts
- Markets are regulated financial contracts
- Prices in cents (1–99), 100 = $1
- Minimum order: $0.01
- US residents only for real trading
- Demo environment available (free virtual funds)

### Demo environment
Set `KALSHI_ENV=demo` in your `.env` to use the demo environment.
Create a demo account at: https://kalshi.com/sign-up

---

## Rate limits

| Platform | Limit |
|----------|-------|
| Polymarket CLOB | ~10 req/s |
| Kalshi | 10 req/s (public), 5 req/s (private) |

## Useful tools

- [Polymarket docs](https://docs.polymarket.com)
- [Kalshi API docs](https://trading-api.kalshi.com/trade-api/v2/docs)
- [py-clob-client](https://github.com/Polymarket/py-clob-client)
