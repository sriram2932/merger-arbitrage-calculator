import unittest
from decimal import Decimal
from pathlib import Path

from merger_arbitrage_calculator.analysis import (
    analyse,
    rank,
    sensitivity_by_acquirer,
    sensitivity_by_days,
    sensitivity_by_entry,
    sensitivity_by_probability,
)
from merger_arbitrage_calculator.model import Deal, load_deals

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample_deals.json"


def deal(**overrides):
    base = dict(
        name="Test deal",
        target="Target Ltd",
        acquirer="Acquirer Ltd",
        deal_type="cash",
        market_price=Decimal("4.20"),
        downside_price=Decimal("3.10"),
        days_to_close=240,
        cash_per_share=Decimal("5.00"),
        cost_per_share=Decimal("0.01"),
        probability=0.70,
    )
    base.update(overrides)
    return Deal(**base)


class TestSpread(unittest.TestCase):
    def test_spread_amount_and_percent(self):
        result = analyse(deal())
        self.assertEqual(result.spread, Decimal("0.80"))
        self.assertAlmostEqual(result.spread_pct, 0.80 / 4.20)

    def test_downside_percent(self):
        result = analyse(deal())
        self.assertAlmostEqual(result.downside_pct, -1.10 / 4.20)

    def test_gain_and_loss_after_costs(self):
        result = analyse(deal())
        self.assertEqual(result.gain_if_closes, Decimal("0.79"))
        self.assertEqual(result.loss_if_breaks, Decimal("1.11"))

    def test_upside_downside_ratio(self):
        result = analyse(deal())
        self.assertAlmostEqual(result.upside_downside_ratio, 0.79 / 1.11)

    def test_annualised_compounded(self):
        result = analyse(deal())
        expected = (5.00 / 4.20) ** (365 / 240) - 1
        self.assertAlmostEqual(result.annualised_compounded, expected)

    def test_annualised_simple(self):
        result = analyse(deal())
        self.assertAlmostEqual(
            result.annualised_simple, (0.80 / 4.20) * 365 / 240
        )

    def test_negative_spread_when_above_offer(self):
        result = analyse(deal(market_price=Decimal("5.20")))
        self.assertLess(result.spread, 0)
        self.assertLess(result.annualised_compounded, 0)
        self.assertIsNone(result.upside_downside_ratio)


class TestProbabilities(unittest.TestCase):
    def test_implied_probability(self):
        result = analyse(deal())
        self.assertAlmostEqual(result.implied_probability, 1.10 / 1.90)

    def test_implied_probability_above_one(self):
        result = analyse(
            deal(
                market_price=Decimal("1.86"),
                downside_price=Decimal("1.40"),
                cash_per_share=Decimal("1.80"),
            )
        )
        self.assertAlmostEqual(result.implied_probability, 1.15)

    def test_breakeven_includes_costs(self):
        result = analyse(deal())
        self.assertAlmostEqual(result.breakeven_probability, 1.11 / 1.90)
        self.assertGreater(
            result.breakeven_probability, result.implied_probability
        )

    def test_dividend_lowers_breakeven(self):
        plain = analyse(deal())
        with_dividend = analyse(deal(dividend_per_share=Decimal("0.10")))
        self.assertLess(
            with_dividend.breakeven_probability, plain.breakeven_probability
        )

    def test_expected_value_at_own_probability(self):
        result = analyse(deal())
        self.assertEqual(result.expected_payoff, Decimal("4.43"))
        self.assertEqual(result.expected_profit, Decimal("0.22"))
        self.assertAlmostEqual(result.expected_return, 0.22 / 4.21)

    def test_expected_value_zero_at_breakeven(self):
        base = analyse(deal())
        result = analyse(deal(probability=base.breakeven_probability))
        self.assertAlmostEqual(float(result.expected_profit), 0.0, places=6)

    def test_no_probability_no_expected_value(self):
        result = analyse(deal(probability=None))
        self.assertIsNone(result.expected_profit)
        self.assertIsNone(result.kelly_fraction)

    def test_probability_for_target_return(self):
        result = analyse(deal())
        needed = result.probability_for_target(0.10)
        check = analyse(deal(probability=needed))
        self.assertAlmostEqual(check.expected_annualised, 0.10, places=6)

    def test_probability_for_target_can_exceed_one(self):
        # Even a certain close pays 5.00, which cannot annualise to
        # 50 percent over 240 days from a 4.21 entry.
        result = analyse(deal())
        self.assertGreater(result.probability_for_target(0.50), 1.0)

    def test_kelly_fraction(self):
        result = analyse(deal())
        ratio = 0.79 / 1.11
        self.assertAlmostEqual(result.kelly_fraction, 0.70 - 0.30 / ratio)

    def test_kelly_negative_when_probability_too_low(self):
        result = analyse(deal(probability=0.40))
        self.assertLess(result.kelly_fraction, 0)


class TestFlags(unittest.TestCase):
    def test_wide_spread_flag(self):
        result = analyse(deal())
        self.assertTrue(any("wide spread" in f for f in result.flags))

    def test_above_offer_flags(self):
        result = analyse(deal(market_price=Decimal("5.20")))
        text = " ".join(result.flags)
        self.assertIn("above the offer", text)
        self.assertIn("above 100 percent", text)

    def test_stock_deal_flag(self):
        result = analyse(
            deal(
                deal_type="stock",
                cash_per_share=Decimal("0"),
                exchange_ratio=Decimal("0.8"),
                acquirer_price=Decimal("10"),
                market_price=Decimal("7.55"),
                downside_price=Decimal("6.20"),
            )
        )
        self.assertTrue(any("stock component" in f for f in result.flags))

    def test_negative_expected_value_flag(self):
        result = analyse(deal(probability=0.40))
        self.assertTrue(
            any("negative expected value" in f for f in result.flags)
        )

    def test_short_close_flag(self):
        result = analyse(deal(days_to_close=20))
        self.assertTrue(any("30 days" in f for f in result.flags))


class TestRankAndSensitivity(unittest.TestCase):
    def setUp(self):
        self.deals = load_deals(SAMPLE)

    def test_rank_by_annualised_puts_widest_first(self):
        results = rank(self.deals, by="annualised")
        self.assertIn("Kestrel", results[0].deal.name)
        self.assertIn("Little India", results[-1].deal.name)

    def test_rank_by_implied_puts_safest_first(self):
        results = rank(self.deals, by="implied")
        self.assertIn("Little India", results[0].deal.name)
        self.assertIn("Kestrel", results[-1].deal.name)

    def test_rank_by_expected(self):
        results = rank(self.deals, by="expected")
        self.assertIn("Kestrel", results[0].deal.name)
        self.assertIn("Little India", results[-1].deal.name)

    def test_rank_unknown_key_raises(self):
        with self.assertRaises(ValueError):
            rank(self.deals, by="vibes")

    def test_sensitivity_by_probability_crosses_zero(self):
        rows = sensitivity_by_probability(deal())
        self.assertEqual(len(rows), 11)
        self.assertLess(rows[0][1], 0)
        self.assertGreater(rows[-1][1], 0)

    def test_sensitivity_by_days_falls_as_wait_grows(self):
        rows = sensitivity_by_days(deal())
        annualised = [value for _, value in rows]
        self.assertEqual(annualised, sorted(annualised, reverse=True))

    def test_sensitivity_by_acquirer_moves_offer(self):
        stock = deal(
            deal_type="stock",
            cash_per_share=Decimal("0"),
            exchange_ratio=Decimal("0.8"),
            acquirer_price=Decimal("10"),
            market_price=Decimal("7.55"),
            downside_price=Decimal("6.20"),
        )
        rows = sensitivity_by_acquirer(stock)
        offers = [offer for _, offer, _ in rows]
        self.assertEqual(offers, sorted(offers))
        self.assertEqual(offers[3], Decimal("8.0"))

    def test_sensitivity_by_entry(self):
        rows = sensitivity_by_entry(deal())
        annualised = [value for _, _, value, _ in rows]
        self.assertEqual(annualised, sorted(annualised, reverse=True))


if __name__ == "__main__":
    unittest.main()
