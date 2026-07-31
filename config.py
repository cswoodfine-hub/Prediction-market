"""Central configuration for the prediction market bot."""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── Paths ─────────────────────────────────────────────────────────────────────
ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
REFERENCES_DIR = ROOT / "references"

# ── API Keys ──────────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
POLYMARKET_API_KEY = os.getenv("POLYMARKET_API_KEY", "")
POLYMARKET_API_SECRET = os.getenv("POLYMARKET_API_SECRET", "")
POLYMARKET_API_PASSPHRASE = os.getenv("POLYMARKET_API_PASSPHRASE", "")
POLYMARKET_PRIVATE_KEY = os.getenv("POLYMARKET_PRIVATE_KEY", "")
KALSHI_EMAIL = os.getenv("KALSHI_EMAIL", "")
KALSHI_PASSWORD = os.getenv("KALSHI_PASSWORD", "")
KALSHI_API_KEY = os.getenv("KALSHI_API_KEY", "")
KALSHI_ENV = os.getenv("KALSHI_ENV", "demo")  # "demo" | "prod"

# ── Platform URLs ─────────────────────────────────────────────────────────────
POLYMARKET_CLOB_URL = "https://clob.polymarket.com"
POLYMARKET_GAMMA_URL = "https://gamma-api.polymarket.com"
KALSHI_BASE_URL = (
    "https://demo-api.kalshi.co/trade-api/v2"
    if KALSHI_ENV == "demo"
    else "https://trading-api.kalshi.com/trade-api/v2"
)

# ── Stage 1: Scan thresholds ──────────────────────────────────────────────────
MIN_VOLUME_24H = 200              # minimum contracts traded in 24h
MAX_DAYS_TO_EXPIRY = 30           # only markets resolving within 30 days
MAX_SPREAD_CENTS = 5              # bid-ask spread in cents (0.05)
PRICE_MOVE_THRESHOLD = 0.10       # 10% move in last 4h triggers flag
VOLUME_SPIKE_MULTIPLIER = 3.0     # today's volume vs 7-day average

# ── Stage 3: Prediction thresholds ───────────────────────────────────────────
MIN_EDGE = 0.04                   # minimum edge to generate a trade signal
MIN_CONFIDENCE = "medium"         # minimum research confidence level
MIN_SOURCE_COUNT = 2              # minimum independent sources required

# ── Stage 4: Risk limits ─────────────────────────────────────────────────────
BANKROLL = float(os.getenv("BANKROLL", "1000.00"))
MAX_SINGLE_POSITION_PCT = 0.05    # 5% of bankroll per trade
MAX_TOTAL_EXPOSURE_PCT = 0.40     # 40% of bankroll in open positions
MAX_CONCURRENT_POSITIONS = 15
DAILY_LOSS_LIMIT_PCT = 0.05       # stop trading if daily loss > 5%
MAX_DRAWDOWN_PCT = 0.08           # block new trades if drawdown > 8%
MAX_DAILY_API_COST_USD = float(os.getenv("MAX_DAILY_API_COST_USD", "50.00"))
KELLY_FRACTION = 0.25             # quarter-Kelly by default
MAX_PRICE_MOVE_ON_EXECUTION = 0.02  # abort if price moves 2% from signal
ORDER_FILL_TIMEOUT_SECONDS = 300  # 5 minutes

# ── Paper trading ─────────────────────────────────────────────────────────────
PAPER_TRADING = os.getenv("PAPER_TRADING", "true").lower() == "true"

# ── Kill switch ───────────────────────────────────────────────────────────────
STOP_FILE = ROOT / "STOP"

# ── AI model ──────────────────────────────────────────────────────────────────
CLAUDE_MODEL = "claude-opus-4-6"
