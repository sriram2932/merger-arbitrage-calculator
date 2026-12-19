# Merger Arbitrage Calculator

I built this to understand what a takeover spread is actually paying
you for.

When a takeover is announced, the target usually trades a little below
the offer value. Buy at the market price, wait for the deal to close,
collect the difference. That difference is the spread, and it looks
like free money until you price the other outcome. If the deal breaks,
the price falls back towards where it traded before anyone wanted to
buy the company. That fall is usually many times bigger than the
spread. The spread is not free money. It is the market paying you to
carry completion risk.

This tool works the numbers both ways. It annualises the spread, works
out the completion probability the market price implies, and then
checks the trade against your own probability estimate. That last step
is the one that matters. A wide spread with a low implied probability
is the market charging for risk, and if your estimate of the chance of
closing is below the break-even level, the trade loses money on
average no matter how good the headline spread looks.

Standard library only. Prices are Decimal, so spreads come out exact.
74 tests.

## The sample deals

`data/sample_deals.json` has eight made up deals with made up
companies. Prices in SGD. Five cash offers, one stock offer, one mixed
cash and shares offer, and one trading above its offer.

| Deal | Type | Offer value | Market | Spread | Annualised | Implied probability | Downside | Upside/downside | Expected return |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Kestrel Foods cash offer | cash | SGD 5.00 | SGD 4.20 | 19.05% | 30.36% | 57.9% | -26.19% | 0.71 | 5.23% |
| Serangoon Media cash offer | cash | SGD 6.50 | SGD 5.90 | 10.17% | 21.70% | 64.7% | -18.64% | 0.53 | -2.96% |
| Northbeam Software stock offer | stock | SGD 8.00 | SGD 7.55 | 5.96% | 12.46% | 75.0% | -17.88% | 0.32 | 2.96% |
| Tanjong Marine mixed offer | mixed | SGD 3.00 | SGD 2.82 | 6.38% | 11.35% | 74.3% | -18.44% | 0.37 | 3.08% |
| Harbourline Logistics cash offer | cash | SGD 2.50 | SGD 2.46 | 1.63% | 10.31% | 93.3% | -22.76% | 0.12 | 1.36% |
| Clementi Healthcare cash offer | cash | SGD 12.00 | SGD 11.95 | 0.42% | 6.29% | 96.7% | -12.13% | 0.02 | 0.00% |
| Jurong Precision cash offer | cash | SGD 3.40 | SGD 3.28 | 3.66% | 4.05% | 81.5% | -16.16% | 0.21 | 1.52% |
| Little India Retail cash offer | cash | SGD 1.80 | SGD 1.86 | -3.23% | -12.45% | 115.0% | -24.73% | n/a | -7.77% |

Expected return uses my own probability for each deal, which is in the
sample file. Three things in this table are worth sitting with.

Serangoon Media is second by annualised return and second last by
expected return. The spread is 10.17 percent and annualises to
21.70 percent, but the break-even probability is 65.3 percent and my
estimate is 55 percent. On my own numbers it loses 2.96 percent on
average. Looks cheap, is not.

Harbourline is the opposite shape. A 1.63 percent spread over 60 days
annualises to 10.31 percent, and the implied probability is
93.3 percent. But look at the upside to downside ratio: 0.12 to 1.
You gain SGD 0.065 a share if it closes and lose SGD 0.565 if it
breaks. Safe deals pay small and punish hard, which is why position
size matters more than the spread.

Little India Retail trades above its SGD 1.80 offer, at SGD 1.86. The
implied probability works out to 115 percent, which is the model
telling you it cannot explain the price. The market is pricing in a
higher bid or a bump. That may be right, but it is a different trade
from merger arbitrage, and the tool flags it instead of pretending
the maths still works.

Clementi Healthcare is a quiet lesson too. It closes in 25 days, the
implied probability is 96.7 percent, and after costs the break-even
probability is 98.0 percent, exactly my estimate. Expected return:
zero. The safest looking deal in the list pays nothing on my numbers
once costs are in.

## What it calculates

For each deal:

- Offer value per share. Cash, or exchange ratio times acquirer price
  for stock deals, or both added together for mixed deals.
- Gross spread in SGD and percent, and the annualised return if the
  deal closes, compounded and simple.
- Downside move if the deal breaks, gain if it closes and loss if it
  breaks, both after dealing costs and any dividend collected while
  waiting. Upside to downside ratio from those two.
- Implied completion probability: (market price minus downside price)
  divided by (offer value minus downside price). This assumes only
  two outcomes and that your downside price is right.
- Break-even probability after costs and dividend. At this
  probability the expected profit is exactly zero.
- Probability needed to expect a target annualised return, 10 percent
  by default. Above 100 percent means out of reach.
- At your own probability: expected payoff, expected profit, expected
  return, expected annualised return, and the full Kelly fraction.
- Position maths if you give a share count: capital in, profit if it
  closes, loss if it breaks, and the hedge for a stock deal, which is
  shorting the exchange ratio of acquirer shares per target share.
- Flags for the situations that should slow you down: trading above
  the offer, implied probability over 100 percent, wide spreads,
  closing within 30 days, stock components that float, and negative
  expected value at your probability.

Ranking can sort by annualised return, spread, implied probability,
upside to downside, or expected return. Ranking by annualised return
alone puts the riskiest deals on top. That is the point of having the
other keys.

Sensitivity tables cover four things: expected return by completion
probability, annualised return if closing takes longer, offer value as
the acquirer price moves on a stock deal, and entry price. The delay
table is my favourite. Harbourline at 30 days annualises to
21.68 percent. At 180 days the same spread is 3.32 percent. Delay is
a cost even when the deal still closes.

## Running it

No dependencies. Python 3.10 or newer.

```bash
python3 scripts/demo.py
python3 -m merger_arbitrage_calculator rank --file data/sample_deals.json
python3 -m merger_arbitrage_calculator rank --file data/sample_deals.json --by expected
python3 -m merger_arbitrage_calculator analyse --file data/sample_deals.json --name Kestrel
python3 -m merger_arbitrage_calculator sensitivity --file data/sample_deals.json --name Northbeam --over acquirer
python3 -m merger_arbitrage_calculator validate --file data/sample_deals.json
```

One deal straight from the command line, no file needed:

```bash
python3 -m merger_arbitrage_calculator calc --market 4.20 --downside 3.10 --days 240 --cash 5.00 --probability 0.7
python3 -m merger_arbitrage_calculator calc --market 7.55 --downside 6.20 --days 180 --ratio 0.8 --acquirer-price 10
```

Output formats are text, Markdown, CSV and JSON with `--format`.
Exit codes: 0 for success, 1 when validation fails or
`--fail-on-flag` trips, 2 for bad input such as a missing file.

Deal files can be JSON (a list, or an object with a `deals` list) or
CSV with the same field names. Each deal needs `days_to_close`, or
`as_of_date` and `expected_close_date` and the tool works the days
out. The fields are documented by the sample file, and `validate`
checks the terms add up: a cash deal needs a cash amount and no
exchange ratio, a stock deal needs a ratio and an acquirer price, a
mixed deal needs both.

Generated examples are in `examples/`: the ranked table as Markdown
and CSV, and a full analysis of all eight deals.

## Tests

```bash
python3 -m unittest discover -s tests
```

74 tests. They cover the offer value for all three deal types, spread
and annualisation maths, implied and break-even probabilities,
expected value crossing zero at the break-even probability, the
probability needed for a target return, Kelly fractions, every flag,
ranking order, all four sensitivity tables, JSON and CSV loading,
date conversion, and the command line exit codes. One bug the tests
caught: the expected payoff was built from a float complement, so
SGD 4.43 came out as 4.4300000000000001240. The weight is Decimal now.

## Honest scope

This is a learning model with simplified assumptions. Sample data
only, made up companies, no live market data, no broker connection,
and no financial advice.

The simplifications, stated plainly:

- Two outcomes only. Real deals get bumped, restructured, delayed,
  partly approved, or closed on different terms. The implied
  probability is only as good as the downside price you feed in, and
  the downside price is a guess.
- The dividend is counted if the deal closes and not if it breaks.
  Real dividend treatment depends on record dates and deal terms.
- Costs are a flat amount per share. No borrow cost for the short
  hedge on stock deals, no financing cost, no tax, no currency risk
  on foreign offers.
- Annualised figures assume the deal closes on the expected day. The
  sensitivity table shows what delay does, but nothing here models
  the chance of delay.
- The Kelly fraction assumes your probability is exactly right. It
  is not. Harbourline gives a full Kelly of 51.5 percent of bankroll,
  which nobody should do on one deal. Half Kelly is the usual sanity
  check, and even that trusts your estimate far too much.
- Nothing here judges whether a deal will actually close. Regulatory
  risk, financing, shareholder votes and break fees are the real work
  of merger arbitrage, and they live outside this calculator.

## Why I built it

This is the third piece in a small finance track I am building to
learn how money maths works under the headline numbers, after a
financial fraud screen and a private equity waterfall. The pattern is
the same each time: the headline figure is simple, and the honest
figure needs the downside priced in. A spread is a price for risk.
Once you can see the implied probability, you can ask the only
question that matters, which is whether you know something the price
does not.
