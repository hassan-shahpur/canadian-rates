"""Rate-shift scenarios and full revaluation of bonds under each one.

Every scenario is a combination of three curve moves, all in basis points
applied to zero rates:
  parallel : same move at every tenor
  twist    : change in the 2s30s slope. Half goes on at 30Y, minus half at 2Y,
             linear in log-tenor between (pivot near 8Y), flat outside.
  belly    : a hump centred on the 6Y point (5-7Y sector)
The interactive dashboard uses exactly the same formulas.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .bonds import Bond
from .curve import YieldCurve


def shift_profile(parallel: float = 0.0, twist: float = 0.0, belly: float = 0.0):
    def f(t):
        t = np.maximum(np.asarray(t, dtype=float), 1e-6)
        w = np.clip((np.log(t) - np.log(2)) / (np.log(30) - np.log(2)), 0, 1)
        hump = np.exp(-0.5 * ((np.log(t) - np.log(6)) / 0.6) ** 2)
        return parallel + twist * (w - 0.5) + belly * hump
    return f


@dataclass
class Scenario:
    name: str
    parallel: float = 0.0
    twist: float = 0.0
    belly: float = 0.0

    @property
    def fn(self):
        return shift_profile(self.parallel, self.twist, self.belly)


SCENARIOS = [
    Scenario("Parallel -200bp", -200),
    Scenario("Parallel -100bp", -100),
    Scenario("Parallel -50bp", -50),
    Scenario("Parallel -25bp", -25),
    Scenario("Parallel +25bp", 25),
    Scenario("Parallel +50bp", 50),
    Scenario("Parallel +100bp", 100),
    Scenario("Parallel +200bp", 200),
    Scenario("Bear flattener (BoC hikes)", 30, -40),
    Scenario("Bull steepener (BoC cuts)", -30, 40),
    Scenario("Bear steepener (term premium)", 25, 50),
    Scenario("Bull flattener (flight to quality)", -25, -50),
    Scenario("Belly cheapens +25bp", 0, 0, 25),
]


def run_scenarios(curve: YieldCurve, bonds: list[Bond], scenarios=SCENARIOS) -> pd.DataFrame:
    """Full revaluation vs. duration and duration+convexity approximations."""
    rows = []
    for b in bonds:
        p0 = b.price(curve)
        y0 = b.ytm(p0)
        D, C = b.modified_duration(y0), b.convexity(y0)
        for s in scenarios:
            p1 = b.price(curve.shifted(s.fn))
            dy = b.ytm(p1) - y0
            rows.append({
                "scenario": s.name,
                "bond": b.name,
                "base_price": p0,
                "new_price": p1,
                "price_change": p1 - p0,
                "pct_change": 100 * (p1 / p0 - 1),
                "yield_change_bp": dy * 1e4,
                "pct_duration_approx": 100 * (-D * dy),
                "pct_dur_convexity_approx": 100 * (-D * dy + 0.5 * C * dy * dy),
            })
    return pd.DataFrame(rows)
