"""Step 1a: read the raw ERP export exactly as delivered."""

import pandas as pd

from distag import config


def read_raw(path=config.RAW_XLSX) -> pd.DataFrame:
    """Return the Master Data sheet untouched (original headers, original values).

    Kept separate from cleaning so the quality report can compare
    "what came in" against "what we produced".
    """
    raw = pd.read_excel(path, sheet_name=config.RAW_SHEET)
    missing = set(config.COLUMN_MAP) - set(raw.columns)
    if missing:
        raise ValueError(f"Raw file is missing expected columns: {sorted(missing)}")
    return raw
