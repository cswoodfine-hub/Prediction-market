"""
Stage 3: PREDICT — Estimate True Probability

Turns research briefs into calibrated probability estimates and trade signals.
Uses Claude with adaptive thinking for multi-perspective analysis.
Logs every prediction for future Brier score calibration.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import anthropic

import config
from stages.research import ResearchBrief

logger = logging.getLogger(__name__)

_client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
_PREDICTIONS_FILE = config.DATA_DIR / "predictions.json"


# ── Data models ───────────────────────────────────────────────────────────────

@dataclass
class TradeSignal:
    prediction_id: str
    market_id: str
    market_name: str
    platform: str
    market_price: float
    model_estimate: float
    edge: float                  # model_estimate - market_price
    expected_value: float        # edge × (1 - market_price) for YES buys
    signal: str                  # "BUY YES" | "BUY NO" | "NO TRADE"
    reasoning: str
    confidence: str
    timestamp: str

    def to_report(self) -> str:
        lines = [
            f"Market: {self.market_name}",
            f"Market Price: {self.market_price:.2f}",
            f"Model Estimate: {self.model_estimate:.2f}",
            f"Edge: {self.edge:+.2f}",
            f"Expected Value: {self.expected_value:+.4f}",
            f"Signal: {self.signal}",
            f"Reasoning: {self.reasoning}",
        ]
        return "\n".join(lines)


# ── Claude prediction prompt ──────────────────────────────────────────────────

_SYSTEM_PROMPT = """You are a quantitative prediction market analyst. Your job is to
estimate calibrated probabilities for binary market outcomes and identify mispricings.

Use multiple analytical perspectives:
1. Base rate: How often do similar events resolve YES historically?
2. Recent evidence: What does the latest information say?
3. Devil's advocate: What could make your estimate wrong?
4. Market wisdom: What might the market know that you don't?

Be calibrated. A 70% estimate should be right about 70% of the time.
Avoid anchoring too heavily on the current market price.

Respond ONLY with a JSON object:
{
  "model_estimate": 0.XX,
  "reasoning": "2-3 sentences explaining your estimate and key factors",
  "base_rate_note": "one sentence on base rates",
  "main_risk": "one sentence on what could make you wrong"
}"""


def _build_prediction_prompt(brief: ResearchBrief) -> str:
    failure_log = ""
    failure_path = config.REFERENCES_DIR / "failure_log.md"
    if failure_path.exists():
        content = failure_path.read_text()[:800]
        failure_log = f"\n\nPast failure patterns to avoid:\n{content}"

    return f"""Estimate the true probability for this prediction market:

Market: {brief.market.name}
Platform: {brief.market.platform}
Current Market Price (Yes): {brief.market.yes_price:.2f}
Days to Expiry: {brief.market.days_to_expiry:.0f}

Research findings:
- News ({brief.news_sentiment}): {brief.news_summary}
- Social ({brief.social_sentiment}): {brief.social_summary}
- Official ({brief.official_sentiment}): {brief.official_summary}
- Research confidence: {brief.confidence}
- Independent sources: {brief.source_count}
- Researcher's consensus estimate: {brief.consensus_probability:.2f}

Your task: Form an independent probability estimate. Do not just echo the research
consensus — think critically about whether it's well-calibrated.{failure_log}"""


def _compute_ev(model_estimate: float, market_price: float, signal: str) -> float:
    """
    Expected value per dollar risked.
    For BUY YES: EV = estimate × (1/price - 1) - (1 - estimate)
    Simplified: EV = (estimate - price) / price
    """
    if signal == "BUY YES" and market_price > 0:
        return (model_estimate - market_price) / market_price
    elif signal == "BUY NO" and market_price < 1:
        return ((1 - model_estimate) - (1 - market_price)) / (1 - market_price)
    return 0.0


def _determine_signal(
    model_estimate: float,
    brief: ResearchBrief,
) -> tuple[str, float]:
    """Return (signal, edge) based on edge and confidence gates."""
    edge_yes = model_estimate - brief.market.yes_price
    edge_no = (1 - model_estimate) - brief.market.no_price

    confidence_ok = brief.confidence in ("medium", "high")
    sources_ok = brief.source_count >= config.MIN_SOURCE_COUNT

    if (
        edge_yes > config.MIN_EDGE
        and confidence_ok
        and sources_ok
    ):
        return "BUY YES", edge_yes
    elif (
        edge_no > config.MIN_EDGE
        and confidence_ok
        and sources_ok
    ):
        return "BUY NO", edge_no
    else:
        return "NO TRADE", max(edge_yes, edge_no)


# ── Prediction logging ────────────────────────────────────────────────────────

def _log_prediction(signal: TradeSignal) -> None:
    """Append prediction to predictions.json for future calibration."""
    predictions = []
    if _PREDICTIONS_FILE.exists():
        try:
            predictions = json.loads(_PREDICTIONS_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            predictions = []

    predictions.append(asdict(signal))
    _PREDICTIONS_FILE.write_text(json.dumps(predictions, indent=2))


# ── Public API ────────────────────────────────────────────────────────────────

def predict_market(brief: ResearchBrief) -> TradeSignal:
    """Generate a trade signal for a single research brief."""
    logger.info("  Predicting: %s", brief.market.name)

    full_text = ""
    with _client.messages.stream(
        model=config.CLAUDE_MODEL,
        max_tokens=1024,
        thinking={"type": "adaptive"},
        output_config={"effort": "high"},
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": _build_prediction_prompt(brief)}],
    ) as stream:
        for event in stream:
            if (
                event.type == "content_block_delta"
                and event.delta.type == "text_delta"
            ):
                full_text += event.delta.text

    # Parse response
    import re
    json_match = re.search(r"\{.*\}", full_text, re.DOTALL)
    try:
        data = json.loads(json_match.group() if json_match else full_text)
    except (json.JSONDecodeError, AttributeError):
        data = {}

    model_estimate = float(data.get("model_estimate", brief.consensus_probability))
    model_estimate = max(0.01, min(0.99, model_estimate))
    reasoning = str(data.get("reasoning", "Insufficient data for reliable estimate."))[:400]

    signal, edge = _determine_signal(model_estimate, brief)
    ev = _compute_ev(model_estimate, brief.market.yes_price, signal)

    trade_signal = TradeSignal(
        prediction_id=str(uuid.uuid4())[:8],
        market_id=brief.market.id,
        market_name=brief.market.name,
        platform=brief.market.platform,
        market_price=brief.market.yes_price,
        model_estimate=model_estimate,
        edge=edge,
        expected_value=ev,
        signal=signal,
        reasoning=reasoning,
        confidence=brief.confidence,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )

    _log_prediction(trade_signal)
    return trade_signal


def run(briefs: list[ResearchBrief]) -> list[TradeSignal]:
    """
    Run Stage 3: generate trade signals for all research briefs.
    Returns all signals (including NO TRADE for tracking purposes).
    """
    logger.info("Stage 3: PREDICT — generating signals for %d markets…", len(briefs))
    signals = []
    for brief in briefs:
        try:
            signal = predict_market(brief)
            signals.append(signal)
            logger.info(
                "  %s → estimate=%.2f edge=%+.2f signal=%s",
                brief.market.name[:50],
                signal.model_estimate,
                signal.edge,
                signal.signal,
            )
        except Exception as e:
            logger.error("Prediction failed for %s: %s", brief.market.name, e)

    actionable = [s for s in signals if s.signal != "NO TRADE"]
    logger.info("  %d actionable signals (of %d total)", len(actionable), len(signals))
    return signals
