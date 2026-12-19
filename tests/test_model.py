import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from merger_arbitrage_calculator.model import Deal, DealBook, load_deals

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample_deals.json"


def cash_deal(**overrides):
    base = dict(
        name="Test deal",
        target="Target Ltd",
        acquirer="Acquirer Ltd",
        deal_type="cash",
        market_price=Decimal("4.20"),
        downside_price=Decimal("3.10"),
        days_to_close=240,
        cash_per_share=Decimal("5.00"),
    )
    base.update(overrides)
    return Deal(**base)


class TestOfferValue(unittest.TestCase):
    def test_cash_offer_value(self):
        self.assertEqual(cash_deal().offer_value, Decimal("5.00"))

    def test_stock_offer_value(self):
        deal = cash_deal(
            deal_type="stock",
            cash_per_share=Decimal("0"),
            exchange_ratio=Decimal("0.8"),
            acquirer_price=Decimal("10"),
        )
        self.assertEqual(deal.offer_value, Decimal("8.0"))

    def test_mixed_offer_value(self):
        deal = cash_deal(
            deal_type="mixed",
            cash_per_share=Decimal("1.20"),
            exchange_ratio=Decimal("0.3"),
            acquirer_price=Decimal("6"),
        )
        self.assertEqual(deal.offer_value, Decimal("3.0"))

    def test_entry_cost_includes_costs(self):
        deal = cash_deal(cost_per_share=Decimal("0.01"))
        self.assertEqual(deal.entry_cost, Decimal("4.21"))

    def test_close_payoff_includes_dividend(self):
        deal = cash_deal(dividend_per_share=Decimal("0.03"))
        self.assertEqual(deal.close_payoff, Decimal("5.03"))


class TestValidation(unittest.TestCase):
    def test_valid_deal_has_no_errors(self):
        self.assertEqual(cash_deal().validate(), [])

    def test_cash_deal_needs_cash(self):
        errors = cash_deal(cash_per_share=Decimal("0")).validate()
        self.assertTrue(any("cash_per_share" in e for e in errors))

    def test_cash_deal_rejects_ratio(self):
        errors = cash_deal(exchange_ratio=Decimal("0.5")).validate()
        self.assertTrue(any("exchange_ratio" in e for e in errors))

    def test_stock_deal_needs_acquirer_price(self):
        deal = cash_deal(
            deal_type="stock",
            cash_per_share=Decimal("0"),
            exchange_ratio=Decimal("0.8"),
        )
        self.assertTrue(any("acquirer_price" in e for e in deal.validate()))

    def test_mixed_deal_needs_both_parts(self):
        deal = cash_deal(deal_type="mixed", exchange_ratio=Decimal("0"))
        self.assertTrue(any("both" in e for e in deal.validate()))

    def test_bad_deal_type(self):
        self.assertTrue(cash_deal(deal_type="barter").validate())

    def test_market_price_must_be_positive(self):
        self.assertTrue(cash_deal(market_price=Decimal("0")).validate())

    def test_days_must_be_positive(self):
        self.assertTrue(cash_deal(days_to_close=0).validate())

    def test_probability_range(self):
        self.assertTrue(cash_deal(probability=1.5).validate())
        self.assertEqual(cash_deal(probability=0.5).validate(), [])

    def test_shares_must_be_positive(self):
        self.assertTrue(cash_deal(shares=0).validate())

    def test_duplicate_names_flagged(self):
        book = DealBook([cash_deal(), cash_deal()])
        self.assertTrue(any("duplicate" in e for e in book.errors()))

    def test_empty_book_flagged(self):
        self.assertTrue(DealBook([]).errors())


class TestLoading(unittest.TestCase):
    def test_sample_file_loads(self):
        deals = load_deals(SAMPLE)
        self.assertEqual(len(deals), 8)
        self.assertEqual(DealBook(deals).errors(), [])

    def test_dates_convert_to_days(self):
        deal = Deal.from_dict(
            {
                "name": "Dated",
                "deal_type": "cash",
                "cash_per_share": 2.5,
                "market_price": 2.46,
                "downside_price": 1.9,
                "as_of_date": "2026-12-20",
                "expected_close_date": "2027-02-18",
            }
        )
        self.assertEqual(deal.days_to_close, 60)

    def test_missing_days_and_dates_raises(self):
        with self.assertRaises(ValueError):
            Deal.from_dict(
                {
                    "name": "No dates",
                    "cash_per_share": 2.5,
                    "market_price": 2.46,
                    "downside_price": 1.9,
                }
            )

    def test_csv_loading(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deals.csv"
            path.write_text(
                "name,target,acquirer,deal_type,cash_per_share,market_price,"
                "downside_price,days_to_close,probability\n"
                "Csv deal,Target,Acquirer,cash,5.00,4.20,3.10,240,0.7\n",
                encoding="utf-8",
            )
            deals = load_deals(path)
        self.assertEqual(len(deals), 1)
        self.assertEqual(deals[0].offer_value, Decimal("5.00"))
        self.assertEqual(deals[0].probability, 0.7)

    def test_plain_list_json_loading(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deals.json"
            path.write_text(
                json.dumps(
                    [
                        {
                            "name": "List deal",
                            "cash_per_share": 5,
                            "market_price": 4.2,
                            "downside_price": 3.1,
                            "days_to_close": 240,
                        }
                    ]
                ),
                encoding="utf-8",
            )
            deals = load_deals(path)
        self.assertEqual(deals[0].name, "List deal")

    def test_find_unique_match(self):
        book = DealBook(load_deals(SAMPLE))
        self.assertIn("Kestrel", book.find("kestrel").name)

    def test_find_unknown_raises(self):
        book = DealBook(load_deals(SAMPLE))
        with self.assertRaises(ValueError):
            book.find("no such deal")

    def test_find_ambiguous_raises(self):
        book = DealBook(load_deals(SAMPLE))
        with self.assertRaises(ValueError):
            book.find("cash offer")


if __name__ == "__main__":
    unittest.main()
