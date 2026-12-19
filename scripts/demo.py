"""Demo: rank the sample deals, then pull two of them apart.

Run from the repo root:

    python3 scripts/demo.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from merger_arbitrage_calculator.analysis import analyse, rank
from merger_arbitrage_calculator.model import DealBook, load_deals
from merger_arbitrage_calculator.report import (
    analysis_text,
    rank_text,
    sensitivity_text,
)

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    book = DealBook(load_deals(ROOT / "data" / "sample_deals.json"))
    errors = book.errors()
    if errors:
        print("\n".join(errors))
        return 1

    print(rank_text(rank(book.deals, by="annualised"), "annualised"))
    print()
    print("The widest spread is not the safest trade. The same deals")
    print("ranked by expected return at my own probabilities:")
    print()
    print(rank_text(rank(book.deals, by="expected"), "expected"))
    print()
    print(analysis_text(analyse(book.find("Harbourline"))))
    print()
    print(analysis_text(analyse(book.find("Serangoon"))))
    print()
    print(sensitivity_text(book.find("Northbeam"), "acquirer"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
