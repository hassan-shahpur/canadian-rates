"""Write the self-contained interactive HTML dashboard."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .bonds import Bond
from .curve import YieldCurve
from .scenarios import SCENARIOS

TEMPLATE = Path(__file__).with_name("dashboard_template.html")


def write_dashboard(curves: dict[str, YieldCurve], bonds: list[Bond], path: Path):
    grid = np.arange(1, 361) / 12  # monthly grid out to 30Y; the page interpolates linearly
    data = {
        "curves": [
            {
                "label": label,
                "date": f"{pd.Timestamp(c.date):%Y-%m-%d}",
                "quotes": {k: float(v) for k, v in c.quotes.items()},
                "z": [round(float(z), 8) for z in c.zero(grid)],
            }
            for label, c in curves.items()
        ],
        "bonds": [{"name": b.name, "coupon": b.coupon, "maturity": b.maturity} for b in bonds],
        "scenarios": [
            {"name": s.name, "parallel": s.parallel, "twist": s.twist, "belly": s.belly}
            for s in SCENARIOS
        ],
    }
    html = TEMPLATE.read_text().replace("/*__DATA__*/", json.dumps(data))
    path.write_text(html)
