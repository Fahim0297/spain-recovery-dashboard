"""Print the Recovery Index for a shock in the terminal.

Run from the backend folder:
    python -m app.report                    # default shock (Covid-19)
    python -m app.report --shock gfc_2008
    python -m app.report --custom 2025-04   # any month as the shock
"""

from __future__ import annotations

import argparse

from app.config import load_registry
from app.inputs import load_inputs
from app.recovery import compute, resolve_window
from app.store import Store


def main() -> None:
    registry = load_registry()
    parser = argparse.ArgumentParser(description="Print the Recovery Index.")
    parser.add_argument("--shock", choices=list(registry.shocks), help="preset shock")
    parser.add_argument("--custom", metavar="YYYY-MM", help="custom shock month")
    args = parser.parse_args()

    store = Store()
    if store.is_empty():
        store.seed_from_snapshot()
    inputs = load_inputs(registry, store)
    window = resolve_window(registry, args.shock, args.custom)
    result = compute(registry, inputs.series, window)

    idx = result.index.index
    baseline = f"{window.baseline_start} to {window.baseline_end}"
    print(f"\n{window.label}: shock {window.shock}, baseline {baseline}")
    if idx.empty:
        print("Not enough data to compute the index for this shock.")
        return
    worst = f"worst {idx.min():.0f} in {idx.idxmin()}"
    print(f"Recovery Index: {idx.iloc[-1]:.0f} in {idx.index[-1]}  ({worst})")
    if (m := result.momentum()) is not None:
        print(f"Pace: {m['change']:+.1f} points over {m['months']} months ({m['direction']})")
    sent = result.sentiment.index
    if not sent.empty:
        print(f"Sentiment signal: {sent.iloc[-1]:.0f} in {sent.index[-1]}")
    v = result.validation
    if v and v.correlation is not None:
        print(f"Check against GDP: correlation {v.correlation:.2f} over {v.quarters} quarters")
    print(f"\n{'Indicator':28} {'role':10} {'score':>6} {'vs baseline':>12}  latest data")
    for r in result.indicators.values():
        if not r.available:
            print(f"{r.indicator.name:28} {r.indicator.role:10} {'n/a':>6}  ({r.reason})")
            continue
        unit = " pts" if r.indicator.compare_as == "points" else "%"
        print(
            f"{r.indicator.name:28} {r.indicator.role:10} {r.scores.iloc[-1]:6.0f} "
            f"{r.change.iloc[-1]:+11.1f}{unit:<3} {r.scores.index[-1]}"
        )
    if inputs.weather_note:
        print(f"\nElectricity: {inputs.weather_note}")


if __name__ == "__main__":
    main()
