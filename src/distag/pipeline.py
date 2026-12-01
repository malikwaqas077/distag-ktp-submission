"""One command from raw Excel to clean outputs:  python -m distag.pipeline

raw Excel -> load -> clean (rename, type, flag) -> validate -> reconcile
          -> sales.parquet -> DuckDB table `sales` -> reports/data_quality.md
"""

import time

import duckdb

from distag import config
from distag.clean import clean
from distag.load import read_raw
from distag.quality import reconcile, write_report
from distag.validate import validate


def build_duckdb(parquet=config.PARQUET, db=config.DUCKDB):
    """Load the Parquet file into DuckDB so dashboard queries take milliseconds."""
    db.unlink(missing_ok=True)
    with duckdb.connect(str(db)) as con:
        con.execute(f"CREATE TABLE sales AS SELECT * FROM read_parquet('{parquet}')")
        return con.execute("SELECT count(*), sum(amount_pence) FROM sales").fetchone()


def run() -> None:
    t0 = time.perf_counter()
    print("1/5 reading raw Excel ...", flush=True)
    raw = read_raw()
    print("2/5 cleaning and flagging ...", flush=True)
    df = clean(raw)
    print("3/5 validating ...", flush=True)
    df = validate(df)
    print("4/5 reconciling to raw ...", flush=True)
    rec = reconcile(raw, df)

    print("5/5 writing Parquet, DuckDB and quality report ...", flush=True)
    config.PARQUET.parent.mkdir(parents=True, exist_ok=True)
    threshold = df.attrs.get("large_txn_threshold")
    df.to_parquet(config.PARQUET, index=False)
    rows, pence = build_duckdb()
    assert rows == len(df) and pence == int(df["amount_pence"].sum()), "DuckDB load mismatch"
    df.attrs["large_txn_threshold"] = threshold
    write_report(raw, df, rec)

    print(f"done in {time.perf_counter() - t0:.1f}s: {rows:,} rows, £{pence / 100:,.2f}")
    print(f"  {config.PARQUET.relative_to(config.ROOT)}")
    print(f"  {config.DUCKDB.relative_to(config.ROOT)}")
    print(f"  {config.QUALITY_REPORT.relative_to(config.ROOT)}")


if __name__ == "__main__":
    run()
