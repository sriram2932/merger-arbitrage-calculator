import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from merger_arbitrage_calculator.analysis import analyse, rank
from merger_arbitrage_calculator.cli import main
from merger_arbitrage_calculator.model import load_deals
from merger_arbitrage_calculator.report import (
    analysis_text,
    rank_markdown,
    rank_text,
    sensitivity_text,
    to_csv,
    to_json,
)

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample_deals.json"


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class TestReports(unittest.TestCase):
    def setUp(self):
        self.deals = load_deals(SAMPLE)
        self.results = rank(self.deals)

    def test_analysis_text_has_key_numbers(self):
        text = analysis_text(analyse(self.deals[0]))
        self.assertIn("Harbourline", text)
        self.assertIn("Implied completion probability: 93.3%", text)
        self.assertIn("SGD 24,650.00", text)

    def test_rank_text_lists_every_deal(self):
        text = rank_text(self.results, "annualised")
        for deal in self.deals:
            self.assertIn(deal.name[:20], text)

    def test_rank_markdown_table(self):
        text = rank_markdown(self.results, "annualised")
        self.assertIn("| Deal |", text)
        self.assertIn("Kestrel Foods cash offer", text)

    def test_json_round_trip(self):
        rows = json.loads(to_json(self.results))
        self.assertEqual(len(rows), 8)
        kestrel = next(r for r in rows if "Kestrel" in r["name"])
        self.assertAlmostEqual(kestrel["implied_probability"], 0.578947, places=5)

    def test_csv_has_header_and_rows(self):
        lines = to_csv(self.results).splitlines()
        self.assertEqual(len(lines), 9)
        self.assertIn("implied_probability", lines[0])

    def test_sensitivity_text_probability(self):
        text = sensitivity_text(self.deals[0], "probability")
        self.assertIn("break-even", text)

    def test_sensitivity_text_acquirer_cash_deal(self):
        text = sensitivity_text(self.deals[0], "acquirer")
        self.assertIn("cash deal", text)

    def test_no_long_dashes_in_reports(self):
        text = rank_text(self.results, "annualised") + "".join(
            analysis_text(r) for r in self.results
        )
        for char in ("\u2014", "\u2013", "\u2212"):
            self.assertNotIn(char, text)


class TestCli(unittest.TestCase):
    def test_validate_sample(self):
        code, out, _ = run_cli(["validate", "--file", str(SAMPLE)])
        self.assertEqual(code, 0)
        self.assertIn("8 deals, all valid", out)

    def test_analyse_one_deal(self):
        code, out, _ = run_cli(
            ["analyse", "--file", str(SAMPLE), "--name", "Kestrel"]
        )
        self.assertEqual(code, 0)
        self.assertIn("30.36%", out)

    def test_rank_json(self):
        code, out, _ = run_cli(
            ["rank", "--file", str(SAMPLE), "--format", "json"]
        )
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)), 8)

    def test_calc_cash_deal(self):
        code, out, _ = run_cli(
            [
                "calc",
                "--market", "4.20",
                "--downside", "3.10",
                "--days", "240",
                "--cash", "5.00",
                "--probability", "0.7",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("Implied completion probability: 57.9%", out)

    def test_calc_stock_deal(self):
        code, out, _ = run_cli(
            [
                "calc",
                "--market", "7.55",
                "--downside", "6.20",
                "--days", "180",
                "--ratio", "0.8",
                "--acquirer-price", "10",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("Offer value per share: SGD 8.00", out)

    def test_sensitivity_command(self):
        code, out, _ = run_cli(
            [
                "sensitivity",
                "--file", str(SAMPLE),
                "--name", "Harbourline",
                "--over", "days",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("annualised return if closing takes longer", out)

    def test_missing_file_exit_2(self):
        code, _, err = run_cli(["validate", "--file", "nope.json"])
        self.assertEqual(code, 2)
        self.assertIn("file not found", err)

    def test_unknown_deal_exit_2(self):
        code, _, _ = run_cli(
            ["analyse", "--file", str(SAMPLE), "--name", "zzz"]
        )
        self.assertEqual(code, 2)

    def test_fail_on_flag_exit_1(self):
        code, _, _ = run_cli(
            ["analyse", "--file", str(SAMPLE), "--fail-on-flag"]
        )
        self.assertEqual(code, 1)

    def test_invalid_file_exit_1_on_validate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(
                json.dumps(
                    [
                        {
                            "name": "Bad",
                            "deal_type": "cash",
                            "market_price": 4.2,
                            "downside_price": 3.1,
                            "days_to_close": 240,
                        }
                    ]
                ),
                encoding="utf-8",
            )
            code, out, _ = run_cli(["validate", "--file", str(path)])
        self.assertEqual(code, 1)
        self.assertIn("cash_per_share", out)


if __name__ == "__main__":
    unittest.main()
