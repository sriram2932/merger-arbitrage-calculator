"""Deal data model and validation.

A deal is one announced takeover. The target trades at a market price
below (usually) the value of the offer. If the deal closes, you get the
offer value. If it breaks, the price falls back towards the downside
price, which is your estimate of where the target would trade with no
deal on the table.

Prices are Decimal so spreads come out exact to the cent. Probabilities
and annualised returns are floats, because they involve powers.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

DEAL_TYPES = ("cash", "stock", "mixed")


def _decimal(value, name: str) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{name} is not a number: {value!r}") from exc


@dataclass
class Deal:
    name: str
    target: str
    acquirer: str
    deal_type: str
    market_price: Decimal
    downside_price: Decimal
    days_to_close: int
    cash_per_share: Decimal = Decimal("0")
    exchange_ratio: Decimal = Decimal("0")
    acquirer_price: Decimal | None = None
    unaffected_price: Decimal | None = None
    dividend_per_share: Decimal = Decimal("0")
    cost_per_share: Decimal = Decimal("0")
    probability: float | None = None
    shares: int | None = None
    note: str = ""

    @property
    def offer_value(self) -> Decimal:
        """What one target share is worth if the deal closes today.

        For stock and mixed deals this moves with the acquirer price,
        so it is only true at the acquirer price you fed in.
        """
        stock_part = Decimal("0")
        if self.exchange_ratio and self.acquirer_price is not None:
            stock_part = self.exchange_ratio * self.acquirer_price
        return self.cash_per_share + stock_part

    @property
    def entry_cost(self) -> Decimal:
        """What you actually pay per share, dealing costs included."""
        return self.market_price + self.cost_per_share

    @property
    def close_payoff(self) -> Decimal:
        """What you receive per share if the deal closes.

        The dividend is added here only. The simplifying assumption is
        that you collect it while waiting for the deal to close, and
        that a broken deal means you sell at the downside price with
        no dividend counted.
        """
        return self.offer_value + self.dividend_per_share

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.name.strip():
            errors.append("deal name is empty")
        if self.deal_type not in DEAL_TYPES:
            errors.append(
                f"{self.name}: deal_type must be one of {', '.join(DEAL_TYPES)}"
            )
        if self.market_price <= 0:
            errors.append(f"{self.name}: market_price must be above zero")
        if self.downside_price < 0:
            errors.append(f"{self.name}: downside_price cannot be negative")
        if self.days_to_close <= 0:
            errors.append(f"{self.name}: days_to_close must be at least 1")
        if self.cash_per_share < 0 or self.exchange_ratio < 0:
            errors.append(f"{self.name}: offer terms cannot be negative")
        if self.deal_type == "cash":
            if self.cash_per_share <= 0:
                errors.append(f"{self.name}: a cash deal needs cash_per_share")
            if self.exchange_ratio:
                errors.append(
                    f"{self.name}: a cash deal should have no exchange_ratio"
                )
        if self.deal_type == "stock":
            if self.exchange_ratio <= 0:
                errors.append(f"{self.name}: a stock deal needs exchange_ratio")
            if self.cash_per_share:
                errors.append(
                    f"{self.name}: a stock deal should have no cash_per_share"
                )
        if self.deal_type == "mixed":
            if self.cash_per_share <= 0 or self.exchange_ratio <= 0:
                errors.append(
                    f"{self.name}: a mixed deal needs both cash and a ratio"
                )
        if self.exchange_ratio and (
            self.acquirer_price is None or self.acquirer_price <= 0
        ):
            errors.append(
                f"{self.name}: a stock component needs a positive acquirer_price"
            )
        if self.offer_value <= 0:
            errors.append(f"{self.name}: offer value works out to zero or less")
        if self.dividend_per_share < 0 or self.cost_per_share < 0:
            errors.append(f"{self.name}: dividend and cost cannot be negative")
        if self.probability is not None and not 0.0 <= self.probability <= 1.0:
            errors.append(f"{self.name}: probability must be between 0 and 1")
        if self.shares is not None and self.shares <= 0:
            errors.append(f"{self.name}: shares must be above zero")
        return errors

    @classmethod
    def from_dict(cls, raw: dict) -> "Deal":
        raw = dict(raw)
        days = raw.get("days_to_close")
        if days in (None, ""):
            days = _days_from_dates(raw)
        probability = raw.get("probability")
        shares = raw.get("shares")
        return cls(
            name=str(raw.get("name", "")).strip(),
            target=str(raw.get("target", "")).strip(),
            acquirer=str(raw.get("acquirer", "")).strip(),
            deal_type=str(raw.get("deal_type", "cash")).strip().lower(),
            market_price=_decimal(raw.get("market_price"), "market_price"),
            downside_price=_decimal(raw.get("downside_price"), "downside_price"),
            days_to_close=int(days),
            cash_per_share=_decimal(raw.get("cash_per_share") or 0, "cash_per_share"),
            exchange_ratio=_decimal(
                raw.get("exchange_ratio") or 0, "exchange_ratio"
            ),
            acquirer_price=(
                _decimal(raw["acquirer_price"], "acquirer_price")
                if raw.get("acquirer_price") not in (None, "")
                else None
            ),
            unaffected_price=(
                _decimal(raw["unaffected_price"], "unaffected_price")
                if raw.get("unaffected_price") not in (None, "")
                else None
            ),
            dividend_per_share=_decimal(
                raw.get("dividend_per_share") or 0, "dividend_per_share"
            ),
            cost_per_share=_decimal(raw.get("cost_per_share") or 0, "cost_per_share"),
            probability=(
                float(probability) if probability not in (None, "") else None
            ),
            shares=int(shares) if shares not in (None, "") else None,
            note=str(raw.get("note", "")).strip(),
        )


def _days_from_dates(raw: dict) -> int:
    as_of = raw.get("as_of_date")
    close = raw.get("expected_close_date")
    if not as_of or not close:
        raise ValueError(
            "each deal needs days_to_close, or as_of_date and expected_close_date"
        )
    start = date.fromisoformat(str(as_of))
    end = date.fromisoformat(str(close))
    return (end - start).days


def load_deals(path: str | Path) -> list[Deal]:
    """Load deals from a JSON file (a list, or {"deals": [...]}) or a CSV."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".csv":
        rows = list(csv.DictReader(text.splitlines()))
        return [Deal.from_dict(row) for row in rows if any(row.values())]
    data = json.loads(text)
    if isinstance(data, dict):
        data = data.get("deals", [])
    if not isinstance(data, list):
        raise ValueError("JSON input must be a list of deals or {'deals': [...]}")
    return [Deal.from_dict(item) for item in data]


@dataclass
class DealBook:
    deals: list[Deal] = field(default_factory=list)

    def errors(self) -> list[str]:
        out: list[str] = []
        seen: set[str] = set()
        for deal in self.deals:
            out.extend(deal.validate())
            key = deal.name.lower()
            if key in seen:
                out.append(f"duplicate deal name: {deal.name}")
            seen.add(key)
        if not self.deals:
            out.append("no deals found")
        return out

    def find(self, name: str) -> Deal:
        matches = [d for d in self.deals if name.lower() in d.name.lower()]
        if len(matches) == 1:
            return matches[0]
        if not matches:
            raise ValueError(f"no deal matching {name!r}")
        names = ", ".join(d.name for d in matches)
        raise ValueError(f"{name!r} matches more than one deal: {names}")
