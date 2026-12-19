"""The merger arbitrage maths.

The whole trade is one question. You can buy the target today at the
market price. If the deal closes you get the offer value, a small gain.
If it breaks you fall back to the downside price, usually a much bigger
loss. The spread is the market paying you to take that risk.

Three numbers do most of the work:

- Annualised return if it closes. A 2 percent spread over 30 days is a
  very different trade from a 2 percent spread over a year.
- Implied completion probability. If the market price sits between the
  downside price and the offer value, you can solve for the probability
  that makes the expected value equal the market price. That is the
  market's implied view, under the strong assumption that there are
  only two outcomes and your downside price is right.
- Expected value at your own probability. If your estimate of the
  chance of closing is higher than the break-even probability, the
  trade has positive expected value on your numbers. If it is lower,
  the headline spread is a trap.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal

from .model import Deal

DAYS_IN_YEAR = 365


@dataclass
class Analysis:
    deal: Deal
    offer_value: Decimal
    spread: Decimal
    spread_pct: float
    downside_loss: Decimal
    downside_pct: float
    gain_if_closes: Decimal
    loss_if_breaks: Decimal
    upside_downside_ratio: float | None
    annualised_simple: float
    annualised_compounded: float
    implied_probability: float | None
    breakeven_probability: float | None
    probability_used: float | None
    expected_payoff: Decimal | None
    expected_profit: Decimal | None
    expected_return: float | None
    expected_annualised: float | None
    kelly_fraction: float | None
    flags: list[str]

    def probability_for_target(self, target_annualised: float) -> float | None:
        """Completion probability needed to expect a target annualised return.

        Returns None when the maths has no answer, for example when the
        offer value is at or below the downside price. A result above 1
        means even a certain close does not reach the target.
        """
        deal = self.deal
        span = deal.close_payoff - deal.downside_price
        if span <= 0:
            return None
        required = float(deal.entry_cost) * (
            1.0 + target_annualised
        ) ** (deal.days_to_close / DAYS_IN_YEAR)
        return (required - float(deal.downside_price)) / float(span)


def _annualised(ratio: float, days: int) -> float:
    if ratio <= 0:
        return -1.0
    return ratio ** (DAYS_IN_YEAR / days) - 1.0


def analyse(deal: Deal) -> Analysis:
    offer = deal.offer_value
    market = deal.market_price
    entry = deal.entry_cost

    spread = offer - market
    spread_pct = float(spread / market)
    downside_loss = market - deal.downside_price
    downside_pct = float((deal.downside_price - market) / market)

    gain = deal.close_payoff - entry
    loss = entry - deal.downside_price
    ratio = float(gain / loss) if loss > 0 and gain > 0 else None

    implied = None
    span = offer - deal.downside_price
    if span > 0:
        implied = float((market - deal.downside_price) / span)

    breakeven = None
    adjusted_span = deal.close_payoff - deal.downside_price
    if adjusted_span > 0:
        breakeven = float((entry - deal.downside_price) / adjusted_span)

    probability = deal.probability
    expected_payoff = expected_profit = None
    expected_return = expected_annualised = kelly = None
    if probability is not None:
        weight = Decimal(str(probability))
        expected_payoff = (
            weight * deal.close_payoff
            + (Decimal("1") - weight) * deal.downside_price
        )
        expected_profit = expected_payoff - entry
        expected_return = float(expected_profit / entry)
        expected_annualised = _annualised(
            float(expected_payoff / entry), deal.days_to_close
        )
        if ratio:
            kelly = probability - (1.0 - probability) / ratio

    flags: list[str] = []
    if market > offer:
        flags.append(
            "trading above the offer value, so the market is pricing in "
            "a higher bid, a bump, or something this model cannot see"
        )
    if implied is not None and implied > 1.0:
        flags.append("implied completion probability is above 100 percent")
    if implied is not None and implied < 0.0:
        flags.append(
            "market price is below the downside price, so the implied "
            "probability is negative and the downside estimate is suspect"
        )
    if deal.downside_price >= market:
        flags.append("downside price is at or above the market price")
    if spread_pct > 0.10:
        flags.append(
            "wide spread, over 10 percent, which usually means the market "
            "sees real completion risk"
        )
    if deal.days_to_close <= 30:
        flags.append(
            "closes within 30 days, so the annualised figure is very "
            "sensitive to a short delay"
        )
    if deal.exchange_ratio:
        flags.append(
            "stock component, so the offer value moves with the acquirer "
            "price and the spread is not locked in"
        )
    if (
        probability is not None
        and breakeven is not None
        and probability < breakeven
    ):
        flags.append(
            "negative expected value at your probability, so on your own "
            "numbers this trade loses money on average"
        )

    return Analysis(
        deal=deal,
        offer_value=offer,
        spread=spread,
        spread_pct=spread_pct,
        downside_loss=downside_loss,
        downside_pct=downside_pct,
        gain_if_closes=gain,
        loss_if_breaks=loss,
        upside_downside_ratio=ratio,
        annualised_simple=spread_pct * DAYS_IN_YEAR / deal.days_to_close,
        annualised_compounded=_annualised(
            float(offer / market), deal.days_to_close
        ),
        implied_probability=implied,
        breakeven_probability=breakeven,
        probability_used=probability,
        expected_payoff=expected_payoff,
        expected_profit=expected_profit,
        expected_return=expected_return,
        expected_annualised=expected_annualised,
        kelly_fraction=kelly,
        flags=flags,
    )


def rank(deals: list[Deal], by: str = "annualised") -> list[Analysis]:
    """Analyse every deal and sort best first by the chosen measure.

    Ranking by annualised return alone puts the riskiest wide spreads
    on top, which is why the other keys exist. Ranking by expected
    return needs your own probability on each deal; deals without one
    sink to the bottom rather than being scored on the market's view.
    """
    results = [analyse(deal) for deal in deals]

    def key(item: Analysis) -> float:
        if by == "annualised":
            return item.annualised_compounded
        if by == "spread":
            return item.spread_pct
        if by == "implied":
            return item.implied_probability if item.implied_probability is not None else -9.0
        if by == "upside-downside":
            return item.upside_downside_ratio if item.upside_downside_ratio is not None else -9.0
        if by == "expected":
            return item.expected_return if item.expected_return is not None else -9.0
        raise ValueError(f"unknown ranking key: {by}")

    return sorted(results, key=key, reverse=True)


def sensitivity_by_probability(
    deal: Deal, steps: int = 10
) -> list[tuple[float, float, float]]:
    """Expected return and annualised expected return at each probability."""
    rows = []
    for i in range(steps + 1):
        probability = i / steps
        result = analyse(replace(deal, probability=probability))
        rows.append(
            (probability, result.expected_return, result.expected_annualised)
        )
    return rows


def sensitivity_by_days(
    deal: Deal, day_options=(30, 60, 90, 180, 270, 365)
) -> list[tuple[int, float]]:
    """Annualised return if the same spread takes longer to close.

    This is the delay risk in one table. The spread does not change,
    but every extra month cuts the annualised return.
    """
    rows = []
    for days in day_options:
        result = analyse(replace(deal, days_to_close=days))
        rows.append((days, result.annualised_compounded))
    return rows


def sensitivity_by_acquirer(
    deal: Deal, moves=(-0.20, -0.10, -0.05, 0.0, 0.05, 0.10, 0.20)
) -> list[tuple[float, Decimal, float]]:
    """Offer value and spread as the acquirer price moves.

    Only meaningful for stock and mixed deals. For a cash deal the
    offer value does not move, and every row is the same.
    """
    rows = []
    base = deal.acquirer_price or Decimal("0")
    for move in moves:
        price = base * Decimal(str(1.0 + move))
        result = analyse(replace(deal, acquirer_price=price))
        rows.append((move, result.offer_value, result.spread_pct))
    return rows


def sensitivity_by_entry(
    deal: Deal, moves=(-0.05, -0.02, 0.0, 0.02, 0.05)
) -> list[tuple[float, Decimal, float, float | None]]:
    """Spread, annualised return and implied probability by entry price."""
    rows = []
    for move in moves:
        price = deal.market_price * Decimal(str(1.0 + move))
        result = analyse(replace(deal, market_price=price))
        rows.append(
            (move, price, result.annualised_compounded, result.implied_probability)
        )
    return rows
