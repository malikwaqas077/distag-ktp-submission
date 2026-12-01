"""Everything, end to end:  uv run python -m distag.run_all  [--fresh]

  1. pipeline   raw Excel -> clean, validated, reconciled Parquet + DuckDB + quality report
  2. forecast   Task 2 backtest, champion, intervals, metrics report
  3. insights   Task 3 analyses and report
  4. boardpack  offline HTML board pack (whole dashboard in one file)
  5. report     technical report PDF (Sections A + C) and management summary PDF
  6. deck       the 10-minute presentation (PowerPoint, with speaker notes)
  7. slides     the same presentation as one HTML file (open in a browser or in Claude)

--fresh rebuilds the clean data from the raw workbook even if it already exists.
The live dashboard is started separately:  make dashboard
"""

from __future__ import annotations

import sys
import time

from distag import config


def main(fresh: bool = False) -> None:
    from distag import boardpack, deck, forecast, insights, pipeline, report, slides_html

    t0 = time.perf_counter()
    steps = [
        ("pipeline", pipeline.run if fresh or not config.PARQUET.exists() else None),
        ("forecast", forecast.run),
        ("insights", insights.run),
        ("board pack", boardpack.run),
        ("reports", report.run),
        ("deck", deck.run),
        ("html slides", slides_html.run),
    ]
    # PDFs, slides and their chart images need a Chrome-family browser. Without one those steps are skipped, not
    # fatal: the data, forecasts, insights, board pack and dashboard do not depend on them.
    needs_browser = {"reports", "deck", "html slides"}
    skipped = []
    for i, (name, fn) in enumerate(steps, 1):
        if fn is None:
            print(f"[{i}/{len(steps)}] {name}: skipped (clean data exists; use --fresh to rebuild)")
            continue
        print(f"[{i}/{len(steps)}] {name}", flush=True)
        if name not in needs_browser:
            fn()
            continue
        try:
            fn()
        except Exception as e:  # noqa: BLE001 - reported and skipped; the ready-made copies stay in reports/
            skipped.append(name)
            first = str(e).splitlines()[0] if str(e) else ""
            print(f"      skipped: {type(e).__name__}: {first}")
            print("      (needs Google Chrome or Microsoft Edge; ready-made copies come with the submission)")
    note = f"  Skipped: {', '.join(skipped)}." if skipped else ""
    print(f"\nall done in {time.perf_counter() - t0:.0f}s.{note}")
    print("Next: make dashboard")


if __name__ == "__main__":
    main(fresh="--fresh" in sys.argv)
