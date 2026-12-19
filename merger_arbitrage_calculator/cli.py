"""Command line interface.

Exit codes: 0 for success, 1 when validation fails or --fail-on-flag
trips, 2 for bad input such as a missing file or an unknown deal name.
"""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal
from pathlib import Path

from .analysis import analyse, rank
from .model import Deal, DealBook, load_deals
from .report import (
    analysis_markdown,
    analysis_text,
    rank_markdown,
    rank_text,
    sensitivity_text,
    to_csv,
    to_json,
)

FORMATS = ("text", "markdown", "csv", "json")


def _load(path: str) -> DealBook:
    book = DealBook(load_deals(path))
    errors = book.errors()
    if errors:
        raise ValueError("invalid deal file:\n" + "\n".join(errors))
    return book


def _emit(results, fmt: str, by: str | None = None, target: float = 0.10) -> None:
    if fmt == "json":
        print(to_json(results))
    elif fmt == "csv":
        print(to_csv(results))
    elif fmt == "markdown":
        if by:
            print(rank_markdown(results, by))
        else:
            print("\n\n".join(analysis_markdown(r, target) for r in results))
    else:
        if by:
            print(rank_text(results, by))
        else:
            print("\n\n".join(analysis_text(r, target) for r in results))


def _flagged(results) -> bool:
    return any(result.flags for result in results)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="merger-arbitrage-calculator",
        description=(
            "Work out merger arbitrage spreads, annualised returns and "
            "implied completion probabilities from sample deal terms."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    analyse_cmd = sub.add_parser("analyse", help="analyse deals from a file")
    analyse_cmd.add_argument("--file", required=True)
    analyse_cmd.add_argument("--name", help="only the deal matching this text")
    analyse_cmd.add_argument("--format", choices=FORMATS, default="text")
    analyse_cmd.add_argument("--target-return", type=float, default=0.10)
    analyse_cmd.add_argument("--fail-on-flag", action="store_true")

    rank_cmd = sub.add_parser("rank", help="rank deals best first")
    rank_cmd.add_argument("--file", required=True)
    rank_cmd.add_argument(
        "--by",
        choices=("annualised", "spread", "implied", "upside-downside", "expected"),
        default="annualised",
    )
    rank_cmd.add_argument("--format", choices=FORMATS, default="text")
    rank_cmd.add_argument("--fail-on-flag", action="store_true")

    calc = sub.add_parser("calc", help="one deal from command line flags")
    calc.add_argument("--name", default="One-off deal")
    calc.add_argument("--target", default="Target")
    calc.add_argument("--acquirer", default="Acquirer")
    calc.add_argument("--market", required=True)
    calc.add_argument("--downside", required=True)
    calc.add_argument("--days", type=int, required=True)
    calc.add_argument("--cash", default="0")
    calc.add_argument("--ratio", default="0")
    calc.add_argument("--acquirer-price")
    calc.add_argument("--dividend", default="0")
    calc.add_argument("--cost", default="0")
    calc.add_argument("--probability", type=float)
    calc.add_argument("--shares", type=int)
    calc.add_argument("--target-return", type=float, default=0.10)
    calc.add_argument("--format", choices=FORMATS, default="text")

    sens = sub.add_parser("sensitivity", help="sensitivity table for one deal")
    sens.add_argument("--file", required=True)
    sens.add_argument("--name", required=True)
    sens.add_argument(
        "--over",
        choices=("probability", "days", "acquirer", "entry"),
        default="probability",
    )

    validate = sub.add_parser("validate", help="check a deal file")
    validate.add_argument("--file", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "validate":
            book = DealBook(load_deals(args.file))
            errors = book.errors()
            if errors:
                for error in errors:
                    print(error)
                return 1
            print(f"{len(book.deals)} deals, all valid.")
            return 0

        if args.command == "calc":
            cash = Decimal(args.cash)
            ratio = Decimal(args.ratio)
            deal_type = (
                "mixed" if cash and ratio else "stock" if ratio else "cash"
            )
            deal = Deal(
                name=args.name,
                target=args.target,
                acquirer=args.acquirer,
                deal_type=deal_type,
                market_price=Decimal(args.market),
                downside_price=Decimal(args.downside),
                days_to_close=args.days,
                cash_per_share=cash,
                exchange_ratio=ratio,
                acquirer_price=(
                    Decimal(args.acquirer_price) if args.acquirer_price else None
                ),
                dividend_per_share=Decimal(args.dividend),
                cost_per_share=Decimal(args.cost),
                probability=args.probability,
                shares=args.shares,
            )
            errors = deal.validate()
            if errors:
                raise ValueError("\n".join(errors))
            _emit([analyse(deal)], args.format, target=args.target_return)
            return 0

        book = _load(args.file)

        if args.command == "analyse":
            deals = [book.find(args.name)] if args.name else book.deals
            results = [analyse(deal) for deal in deals]
            _emit(results, args.format, target=args.target_return)
            return 1 if args.fail_on_flag and _flagged(results) else 0

        if args.command == "rank":
            results = rank(book.deals, by=args.by)
            _emit(results, args.format, by=args.by)
            return 1 if args.fail_on_flag and _flagged(results) else 0

        if args.command == "sensitivity":
            print(sensitivity_text(book.find(args.name), args.over))
            return 0

    except FileNotFoundError:
        print(f"file not found: {getattr(args, 'file', '')}", file=sys.stderr)
        return 2
    except (ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
