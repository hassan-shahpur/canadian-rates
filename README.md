# Canadian Rates Project

Builds the **Government of Canada yield curve** from live Bank of Canada data and shows
**how bond prices move when rates shift**.

![Government of Canada par, zero and forward curves](docs/1_yield_curve.png)

![Bond price change under rate scenarios](docs/5_scenario_heatmap.png)

## Setup

Needs Python 3.10+ and an internet connection for the first run.

```bash
git clone https://github.com/hassan-shahpur/canadian-rates.git
cd canadian-rates
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\pip install -r requirements.txt
```

## Run it

```bash
.venv/bin/python run.py --open        # build everything and open the dashboard
.venv/bin/python run.py --refresh     # force a fresh download (otherwise cached 12h)
.venv/bin/python run.py --date 2024-06-03   # build the curve as of a past date
```

The first run downloads the data into `data/` and writes the results to `output/`. Neither folder is
tracked in git.

## What you get (in `output/`)

| File | What it shows |
|---|---|
| `dashboard.html` | **Interactive**: sliders for parallel shift, twist and belly moves, plus preset scenarios. Bonds reprice live. Switch between par, zero and forward curves, and pick a past curve date. |
| `1_yield_curve.png` | Today's par, zero and forward curves with the Bank of Canada quotes |
| `2_curve_history.png` | Curve today vs 1 month, 1 year and 2 years ago |
| `3_curve_slope.png` | 2s10s and 2s30s spreads over 3 years (inversion and re-steepening) |
| `4_price_vs_shift.png` | Price vs parallel shift: full repricing vs duration vs duration + convexity |
| `5_scenario_heatmap.png` | % price change for each bond under 13 scenarios |
| `6_key_rate_durations.png` | Where along the curve each bond's rate risk sits |
| `curve.csv`, `bond_risk.csv`, `scenarios.csv` | The numbers behind the charts |

## How it works

**Data** (`canrates/boc.py`): Bank of Canada Valet API.
- T-bill yields 1M/3M/6M/1Y (series V80691342/44/45/46)
- Benchmark GoC bond yields 2/3/5/7/10/long (BD.CDN.*.DQ.YLD); the "long" benchmark is treated as 30Y.

**Curve** (`canrates/curve.py`)
1. Bills give discount factors directly: DF = 1 / (1 + y·t).
2. The 6M and 1Y discount factors give a 1Y semi-annual par yield. Benchmark bonds trade near par,
   so their yields are used as par yields.
3. A natural cubic spline interpolates the par yields onto a semi-annual grid.
   Discount factors are then **bootstrapped** one coupon date at a time:
   DF(Tₙ) = (1 − c/2 · Σ DF(Tᵢ)) / (1 + c/2).
4. Zero rates (continuously compounded) are interpolated with PCHIP.
   Check: the curve reprices every benchmark back to its quoted yield.

**Bonds** (`canrates/bonds.py`): hypothetical new 2/5/10/30Y GoC bonds with coupons equal to today's par yield,
rounded to ¼%. For each bond the code computes price, yield to maturity, modified duration, convexity, DV01 and
key-rate durations (KRDs). The KRDs add up to the bond's total duration.

**Scenarios** (`canrates/scenarios.py`): moves are applied to the zero curve and built from three pieces:
- **parallel**: the same move at every tenor
- **twist**: the change in the 2s30s slope. Half goes on at 30Y and minus half at 2Y, linear in log-tenor between.
- **belly**: a hump centred on 6Y

Presets include BoC hike (bear flattener), BoC cut (bull steepener), term-premium (bear steepener) and
flight-to-quality (bull flattener). Every bond is **fully repriced** off the shifted curve, and the result is
compared with the duration and duration + convexity approximations.

## Notes and limitations
- A parallel shift of the *continuously-compounded zero* curve moves semi-annual bond yields by slightly more
  (+100bp zero shift is about +102bp of yield).
- There are no data points between 10Y and 30Y, so the forward curve's hump there depends on the interpolation.
- Prices are clean prices for bonds issued today, with no accrued interest. Pricing ignores repo, liquidity and
  on-the-run effects.
- Benchmark yield data comes from CanDeal via the Bank of Canada and is for reference/personal use only.
