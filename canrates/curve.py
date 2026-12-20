"""Bootstrap a Government of Canada zero curve from Bank of Canada quotes.

Method
------
1. T-bills (1M-1Y) give discount factors directly: DF = 1 / (1 + y * t).
2. The 6M and 1Y bill discount factors give a 1Y semi-annual par yield,
   which joins the benchmark bond yields (2-30Y) as par-yield nodes.
   (Benchmark bonds trade close to par, so their yields are treated as par yields.)
3. Par yields are interpolated (natural cubic spline) onto a semi-annual grid and
   discount factors are bootstrapped one coupon date at a time:
       DF(T_n) = (1 - c/2 * sum_{i<n} DF(T_i)) / (1 + c/2)
4. Continuously-compounded zero rates z(t) = -ln DF(t) / t are interpolated
   with PCHIP; the curve is flat outside the first/last node.
"""
from __future__ import annotations

from typing import Callable, Mapping

import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator

BILL_TENORS = {"1M": 1 / 12, "3M": 0.25, "6M": 0.5, "1Y": 1.0}
BOND_TENORS = {"2Y": 2.0, "3Y": 3.0, "5Y": 5.0, "7Y": 7.0, "10Y": 10.0, "30Y": 30.0}
ALL_TENORS = {**BILL_TENORS, **BOND_TENORS}


class YieldCurve:
    def __init__(self, times, zeros, date=None, quotes: Mapping[str, float] | None = None):
        self.times = np.asarray(times, dtype=float)
        self.zeros = np.asarray(zeros, dtype=float)
        self.date = date
        self.quotes = dict(quotes or {})
        self._z = PchipInterpolator(self.times, self.zeros, extrapolate=False)

    # ---------- construction ----------
    @classmethod
    def from_boc_quotes(cls, quotes: Mapping[str, float], date=None) -> "YieldCurve":
        """`quotes` maps tenor label (e.g. '2Y') to yield in percent."""
        df: dict[float, float] = {}
        for label, t in BILL_TENORS.items():
            y = quotes[label] / 100
            df[t] = 1.0 / (1.0 + y * t)

        par_t = [1.0]
        par_c = [2 * (1 - df[1.0]) / (df[0.5] + df[1.0])]
        for label, t in BOND_TENORS.items():
            par_t.append(t)
            par_c.append(quotes[label] / 100)
        par = CubicSpline(par_t, par_c, bc_type="natural")

        annuity = 0.5 * (df[0.5] + df[1.0])  # sum of 0.5 * DF over prior coupon dates
        for k in range(3, 61):  # T = 1.5, 2.0, ..., 30.0
            T = k / 2
            c = float(par(T))
            d = (1 - c * annuity) / (1 + c / 2)
            df[T] = d
            annuity += 0.5 * d

        times = np.array(sorted(df))
        dfs = np.array([df[t] for t in times])
        return cls(times, -np.log(dfs) / times, date, quotes)

    # ---------- queries ----------
    def zero(self, t):
        """Continuously-compounded zero rate (decimal)."""
        t = np.clip(np.asarray(t, dtype=float), self.times[0], self.times[-1])
        return self._z(t)

    def df(self, t):
        t = np.asarray(t, dtype=float)
        return np.exp(-self.zero(t) * t)

    def forward(self, t, h: float = 1e-4):
        """Instantaneous forward rate f(t) = d/dt [z(t) t] (decimal)."""
        t = np.asarray(t, dtype=float)
        lo = np.maximum(t - h, 1e-6)
        hi = t + h
        return (self.zero(hi) * hi - self.zero(lo) * lo) / (hi - lo)

    def par_yield(self, T, freq: int = 2):
        """Par coupon (decimal, paid `freq` times a year) for maturity T."""
        out = []
        for m in np.atleast_1d(T):
            # Coupon dates count back from maturity; a short first period accrues
            # only its own length, so the par curve is smooth between coupon dates.
            pay = np.sort(m - np.arange(int(np.ceil(m * freq - 1e-9))) / freq)
            pay = pay[pay > 1e-9]
            accrual = np.diff(np.concatenate([[0.0], pay]))
            out.append((1 - self.df(m)) / (accrual * self.df(pay)).sum())
        out = np.array(out)
        return out if np.ndim(T) else out[0]

    # ---------- scenarios ----------
    def shifted(self, shift_bp: Callable[[np.ndarray], np.ndarray]) -> "YieldCurve":
        """New curve with zero rates moved by shift_bp(t) basis points."""
        return YieldCurve(self.times, self.zeros + shift_bp(self.times) / 1e4, self.date, self.quotes)
