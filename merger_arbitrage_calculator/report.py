"""Text, Markdown, CSV and JSON output."""

from __future__ import annotations

import csv
import io
import json
from decimal import Decimal

from .analysis import (
    Analysis,
    sensitivity_by_acquirer,
    sensitivity_by_days,
    sensitivity_by_entry,
    sensitivity_by_probability,
)
from .model import Deal


def money(value: Decimal | float | None) -> str:
    if value is None:
        return "n/a"
    return f"SGD {Decimal(str(value)):,.2f}"


def share_money(value: Decimal | float | None) -> str:
    """Per share money, keeping the half cents that spreads live in."""
    if value is None:
        return "n/a"
    return f"SGD {price(value)}"


def price(value: Decimal | float | None) -> str:
    if value is None:
        return "n/a"
    text = f"{Decimal(str(value)):,.4f}"
    whole, _, frac = text.partition(".")
    frac = frac.rstrip("0").ljust(2, "0")
    return f"{whole}.{frac}"


def pct(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    if value == 0:
        value = 0.0
    text = f"{value * 100:.{digits}f}%"
    return text.replace("-0.", "0.", 1) if float(text[:-1]) == 0 else text


def _terms(deal: Deal) -> str:
    if deal.deal_type == "cash":
        return f"cash {share_money(deal.cash_per_share)} per share"
    if deal.deal_type == "stock":
        return (
            f"{price(deal.exchange_ratio)} acquirer shares per target share, "
            f"acquirer at {share_money(deal.acquirer_price)}"
        )
    return (
        f"cash {share_money(deal.cash_per_share)} plus "
        f"{price(deal.exchange_ratio)} acquirer shares per target share, "
        f"acquirer at {share_money(deal.acquirer_price)}"
    )


def analysis_text(result: Analysis, target_annualised: float = 0.10) -> str:
    deal = result.deal
    lines = [
        deal.name,
        f"  {deal.target} to be acquired by {deal.acquirer}",
        f"  Terms: {_terms(deal)}",
        f"  Offer value per share: {share_money(result.offer_value)}",
        f"  Market price: {share_money(deal.market_price)}"
        + (
            f" (unaffected price {share_money(deal.unaffected_price)})"
            if deal.unaffected_price is not None
            else ""
        ),
        f"  Downside price if it breaks: {share_money(deal.downside_price)}",
        f"  Expected days to close: {deal.days_to_close}",
        "",
        f"  Gross spread: {share_money(result.spread)} ({pct(result.spread_pct)})",
        f"  Annualised if it closes: {pct(result.annualised_compounded)} "
        f"compounded, {pct(result.annualised_simple)} simple",
        f"  Downside move: {pct(result.downside_pct)}",
        f"  Gain if it closes: {share_money(result.gain_if_closes)} per share "
        f"(after {share_money(deal.cost_per_share)} costs"
        + (
            f", including {share_money(deal.dividend_per_share)} dividend"
            if deal.dividend_per_share
            else ""
        )
        + ")",
        f"  Loss if it breaks: {share_money(result.loss_if_breaks)} per share",
    ]
    if result.upside_downside_ratio is not None:
        lines.append(
            f"  Upside to downside ratio: {result.upside_downside_ratio:.2f} to 1"
        )
    if result.implied_probability is not None:
        lines.append(
            f"  Implied completion probability: {pct(result.implied_probability, 1)}"
        )
    if result.breakeven_probability is not None:
        lines.append(
            "  Break-even probability after costs and dividend: "
            f"{pct(result.breakeven_probability, 1)}"
        )
    needed = result.probability_for_target(target_annualised)
    if needed is not None:
        note = " (above 100 percent, so out of reach)" if needed > 1 else ""
        lines.append(
            f"  Probability needed for {pct(target_annualised, 0)} annualised "
            f"expected return: {pct(needed, 1)}{note}"
        )
    if result.probability_used is not None:
        lines += [
            "",
            f"  At your probability of {pct(result.probability_used, 0)}:",
            f"    Expected payoff: {share_money(result.expected_payoff)} per share",
            f"    Expected profit: {share_money(result.expected_profit)} per share "
            f"({pct(result.expected_return)} over {deal.days_to_close} days, "
            f"{pct(result.expected_annualised)} annualised)",
        ]
        if result.kelly_fraction is not None:
            lines.append(
                f"    Full Kelly fraction: {pct(result.kelly_fraction, 1)} of "
                "bankroll (half Kelly is the usual sanity check)"
            )
    if deal.shares:
        lines += [
            "",
            f"  Position of {deal.shares:,} shares:",
            f"    Capital in: {money(deal.entry_cost * deal.shares)}",
            f"    Profit if it closes: {money(result.gain_if_closes * deal.shares)}",
            f"    Loss if it breaks: {money(result.loss_if_breaks * deal.shares)}",
        ]
        if deal.exchange_ratio:
            hedge = deal.exchange_ratio * deal.shares
            lines.append(
                f"    Hedge for a stock deal: short {price(hedge)} acquirer "
                "shares to lock in the spread"
            )
    if deal.note:
        lines += ["", f"  Note: {deal.note}"]
    if result.flags:
        lines += ["", "  Flags:"]
        lines += [f"    - {flag}" for flag in result.flags]
    return "\n".join(lines)


def rank_text(results: list[Analysis], by: str) -> str:
    header = (
        f"{'Deal':<38} {'Spread':>8} {'Annualised':>11} "
        f"{'Implied':>8} {'Downside':>9} {'Up/Down':>8} {'Expected':>9}"
    )
    lines = [f"Ranked by {by}, best first.", "", header, "-" * len(header)]
    for result in results:
        lines.append(
            f"{result.deal.name[:38]:<38} {pct(result.spread_pct):>8} "
            f"{pct(result.annualised_compounded):>11} "
            f"{pct(result.implied_probability, 1):>8} "
            f"{pct(result.downside_pct):>9} "
            f"{(f'{result.upside_downside_ratio:.2f}' if result.upside_downside_ratio is not None else 'n/a'):>8} "
            f"{pct(result.expected_return):>9}"
        )
    lines += [
        "",
        "Expected return uses your own probability for each deal.",
        "A high annualised figure with a low implied probability is the",
        "market charging for risk, not a free lunch.",
    ]
    return "\n".join(lines)


def rank_markdown(results: list[Analysis], by: str) -> str:
    lines = [
        f"Ranked by {by}, best first.",
        "",
        "| Deal | Type | Offer value | Market | Spread | Annualised | "
        "Implied probability | Downside | Upside/downside | Expected return |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for result in results:
        deal = result.deal
        lines.append(
            f"| {deal.name} | {deal.deal_type} | {money(result.offer_value)} | "
            f"{money(deal.market_price)} | {pct(result.spread_pct)} | "
            f"{pct(result.annualised_compounded)} | "
            f"{pct(result.implied_probability, 1)} | {pct(result.downside_pct)} | "
            f"{(f'{result.upside_downside_ratio:.2f}' if result.upside_downside_ratio is not None else 'n/a')} | "
            f"{pct(result.expected_return)} |"
        )
    return "\n".join(lines)


def analysis_markdown(result: Analysis, target_annualised: float = 0.10) -> str:
    deal = result.deal
    lines = [
        f"## {deal.name}",
        "",
        f"{deal.target} to be acquired by {deal.acquirer}. Terms: {_terms(deal)}.",
        "",
        "| Item | Value |",
        "| --- | ---: |",
        f"| Offer value per share | {money(result.offer_value)} |",
        f"| Market price | {money(deal.market_price)} |",
        f"| Downside price | {money(deal.downside_price)} |",
        f"| Days to close | {deal.days_to_close} |",
        f"| Gross spread | {money(result.spread)} ({pct(result.spread_pct)}) |",
        f"| Annualised if it closes | {pct(result.annualised_compounded)} |",
        f"| Downside move | {pct(result.downside_pct)} |",
        f"| Implied completion probability | {pct(result.implied_probability, 1)} |",
        f"| Break-even probability | {pct(result.breakeven_probability, 1)} |",
    ]
    needed = result.probability_for_target(target_annualised)
    if needed is not None:
        lines.append(
            f"| Probability needed for {pct(target_annualised, 0)} annualised "
            f"| {pct(needed, 1)} |"
        )
    if result.probability_used is not None:
        lines += [
            f"| Your probability | {pct(result.probability_used, 0)} |",
            f"| Expected profit per share | {money(result.expected_profit)} |",
            f"| Expected return | {pct(result.expected_return)} |",
            f"| Expected annualised return | {pct(result.expected_annualised)} |",
        ]
    if result.flags:
        lines += ["", "Flags:", ""] + [f"- {flag}" for flag in result.flags]
    return "\n".join(lines)


def to_rows(results: list[Analysis]) -> list[dict]:
    rows = []
    for result in results:
        deal = result.deal
        rows.append(
            {
                "name": deal.name,
                "target": deal.target,
                "acquirer": deal.acquirer,
                "deal_type": deal.deal_type,
                "offer_value": float(result.offer_value),
                "market_price": float(deal.market_price),
                "downside_price": float(deal.downside_price),
                "days_to_close": deal.days_to_close,
                "spread": float(result.spread),
                "spread_pct": round(result.spread_pct, 6),
                "annualised_compounded": round(result.annualised_compounded, 6),
                "annualised_simple": round(result.annualised_simple, 6),
                "downside_pct": round(result.downside_pct, 6),
                "gain_if_closes": float(result.gain_if_closes),
                "loss_if_breaks": float(result.loss_if_breaks),
                "upside_downside_ratio": (
                    round(result.upside_downside_ratio, 6)
                    if result.upside_downside_ratio is not None
                    else None
                ),
                "implied_probability": (
                    round(result.implied_probability, 6)
                    if result.implied_probability is not None
                    else None
                ),
                "breakeven_probability": (
                    round(result.breakeven_probability, 6)
                    if result.breakeven_probability is not None
                    else None
                ),
                "probability_used": result.probability_used,
                "expected_profit_per_share": (
                    float(result.expected_profit)
                    if result.expected_profit is not None
                    else None
                ),
                "expected_return": (
                    round(result.expected_return, 6)
                    if result.expected_return is not None
                    else None
                ),
                "expected_annualised": (
                    round(result.expected_annualised, 6)
                    if result.expected_annualised is not None
                    else None
                ),
                "kelly_fraction": (
                    round(result.kelly_fraction, 6)
                    if result.kelly_fraction is not None
                    else None
                ),
                "flags": result.flags,
            }
        )
    return rows


def to_json(results: list[Analysis]) -> str:
    return json.dumps(to_rows(results), indent=2)


def to_csv(results: list[Analysis]) -> str:
    rows = to_rows(results)
    if not rows:
        return ""
    buffer = io.StringIO()
    fieldnames = [key for key in rows[0] if key != "flags"] + ["flags"]
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        row = dict(row)
        row["flags"] = "; ".join(row["flags"])
        writer.writerow(row)
    return buffer.getvalue().rstrip("\n")


def sensitivity_text(deal: Deal, over: str) -> str:
    if over == "probability":
        lines = [
            f"{deal.name}: expected return by completion probability",
            "",
            f"{'Probability':>12} {'Expected return':>16} {'Annualised':>12}",
        ]
        for probability, expected, annualised in sensitivity_by_probability(deal):
            lines.append(
                f"{pct(probability, 0):>12} {pct(expected):>16} {pct(annualised):>12}"
            )
        lines += [
            "",
            "The expected return crosses zero at the break-even probability.",
        ]
        return "\n".join(lines)
    if over == "days":
        lines = [
            f"{deal.name}: annualised return if closing takes longer",
            "",
            f"{'Days':>6} {'Annualised':>12}",
        ]
        for days, annualised in sensitivity_by_days(deal):
            marker = "  (expected)" if days == deal.days_to_close else ""
            lines.append(f"{days:>6} {pct(annualised):>12}{marker}")
        lines += [
            "",
            "Same spread, longer wait, lower annualised return.",
            "Delay is a cost even when the deal still closes.",
        ]
        return "\n".join(lines)
    if over == "acquirer":
        if not deal.exchange_ratio:
            return (
                f"{deal.name} is a cash deal. The offer value does not move "
                "with the acquirer price, so there is nothing to sensitise."
            )
        lines = [
            f"{deal.name}: offer value as the acquirer price moves",
            "",
            f"{'Acquirer move':>14} {'Offer value':>14} {'Spread':>9}",
        ]
        for move, offer, spread_pct in sensitivity_by_acquirer(deal):
            lines.append(
                f"{pct(move, 0):>14} {money(offer):>14} {pct(spread_pct):>9}"
            )
        lines += [
            "",
            "Shorting the exchange ratio of acquirer shares per target",
            "share is how traders lock this spread in.",
        ]
        return "\n".join(lines)
    if over == "entry":
        lines = [
            f"{deal.name}: entry price sensitivity",
            "",
            f"{'Entry move':>11} {'Entry price':>13} {'Annualised':>12} {'Implied':>9}",
        ]
        for move, entry, annualised, implied in sensitivity_by_entry(deal):
            lines.append(
                f"{pct(move, 0):>11} {money(entry):>13} "
                f"{pct(annualised):>12} {pct(implied, 1):>9}"
            )
        return "\n".join(lines)
    raise ValueError(f"unknown sensitivity: {over}")
