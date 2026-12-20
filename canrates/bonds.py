"""Fixed-coupon Government of Canada style bonds (semi-annual coupons)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import brentq

from .curve import YieldCurve

KEY_RATES = [1.0, 2.0, 5.0, 10.0, 30.0]


@dataclass
class Bond:
    name: str
    coupon: float      # annual coupon, decimal (0.0325 = 3.25%)
    maturity: float    # years
    freq: int = 2
    face: float = 100.0

    def cashflows(self):
        n = max(1, int(round(self.maturity * self.freq)))
        times = self.maturity - np.arange(n)[::-1] / self.freq
        amounts = np.full(n, self.face * self.coupon / self.freq)
        amounts[-1] += self.face
        keep = times > 1e-9
        return times[keep], amounts[keep]

    # ---------- pricing ----------
    def price(self, curve: YieldCurve) -> float:
        t, cf = self.cashflows()
        return float((cf * curve.df(t)).sum())

    def price_from_yield(self, y: float) -> float:
        t, cf = self.cashflows()
        return float((cf / (1 + y / self.freq) ** (self.freq * t)).sum())

    def ytm(self, price: float) -> float:
        return brentq(lambda y: self.price_from_yield(y) - price, -0.05, 1.0)

    # ---------- risk (yield-based) ----------
    def modified_duration(self, y: float, h: float = 1e-4) -> float:
        p0 = self.price_from_yield(y)
        return (self.price_from_yield(y - h) - self.price_from_yield(y + h)) / (2 * h * p0)

    def convexity(self, y: float, h: float = 1e-4) -> float:
        p0 = self.price_from_yield(y)
        return (self.price_from_yield(y - h) + self.price_from_yield(y + h) - 2 * p0) / (h * h * p0)

    def dv01(self, y: float) -> float:
        """Price change for a 1bp fall in yield, per 100 face."""
        return self.modified_duration(y) * self.price_from_yield(y) * 1e-4

    # ---------- risk (curve-based) ----------
    def key_rate_durations(self, curve: YieldCurve, keys=KEY_RATES, bump_bp: float = 1.0) -> dict:
        """Sensitivity to a triangular 1bp bump of the zero curve at each key tenor.

        The bumps sum to a parallel shift, so the KRDs add up to effective duration.
        """
        p0 = self.price(curve)
        out = {}
        for i, k in enumerate(keys):
            left = keys[i - 1] if i > 0 else None
            right = keys[i + 1] if i < len(keys) - 1 else None

            def tri(t, k=k, left=left, right=right):
                t = np.asarray(t, dtype=float)
                w = np.zeros_like(t)
                w = np.where((t <= k) & (left is None), 1.0, w)
                w = np.where((t >= k) & (right is None), 1.0, w)
                if left is not None:
                    m = (t > left) & (t <= k)
                    w = np.where(m, (t - left) / (k - left), w)
                if right is not None:
                    m = (t >= k) & (t < right)
                    w = np.where(m, (right - t) / (right - k), w)
                return w

            up = self.price(curve.shifted(lambda t: bump_bp * tri(t)))
            dn = self.price(curve.shifted(lambda t: -bump_bp * tri(t)))
            out[f"{k:g}Y"] = (dn - up) / (2 * p0 * bump_bp * 1e-4)
        return out


def benchmark_bonds(curve: YieldCurve, tenors=(2, 5, 10, 30)) -> list[Bond]:
    """Hypothetical new-issue GoC bonds: coupon = curve par yield rounded to 1/4%."""
    bonds = []
    for T in tenors:
        c = round(curve.par_yield(T) * 400) / 400
        bonds.append(Bond(f"GoC {c * 100:.2f}% {T}Y", c, float(T)))
    return bonds
