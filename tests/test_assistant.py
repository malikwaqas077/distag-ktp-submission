"""The assistant's tools: read-only SQL and the company-knowledge store (no API calls)."""

import pytest

from distag import assistant as A
from distag import config


def test_sql_tool_is_read_only():
    for bad in ["DROP TABLE sales", "SELECT 1; DELETE FROM sales", "INSERT INTO sales VALUES (1)", "COPY sales TO 'x.csv'"]:
        assert A.run_sql(bad).startswith("ERROR")


def test_sql_tool_answers(real_sales):
    out = A.run_sql("SELECT year, round(sum(amount)/1e6, 2) AS m FROM sales GROUP BY year ORDER BY year")
    assert "2026,11.44" in out


def test_sql_errors_come_back_as_text():
    if not config.PARQUET.exists():
        pytest.skip("needs data")
    assert A.run_sql("SELECT nonsense FROM sales").startswith("ERROR")


def test_knowledge_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "KNOWLEDGE", tmp_path / "notes.jsonl")
    assert "nothing saved" in A.knowledge_text()
    A.save_knowledge("Customer 775 / 777", "Same business; moved to a new account in April 2025.", "Tanya")
    assert "Customer 775 / 777" in A.knowledge_text()
    assert A.run_tool("save_company_knowledge", {"topic": "2.H", "fact": "Hydraulics.", "given_by": ""}).startswith("Saved")
    assert len(A.load_knowledge()) == 2
    A.delete_knowledge(0)
    assert [n["topic"] for n in A.load_knowledge()] == ["2.H"]


def test_every_page_has_suggestions():
    assert len(A.SUGGESTIONS) == 8 and all(len(v) == 3 for v in A.SUGGESTIONS.values())


def test_chart_tool_draws_and_rejects_bad_specs(real_sales):
    spec = {
        "sql": "SELECT t1, year, sum(amount) AS sales FROM sales "
        "WHERE t1 IN ('1.T','2.H') AND year IN (2025, 2026) GROUP BY 1, 2",
        "chart_type": "grouped_bar",
        "x": "t1",
        "y": "sales",
        "series": "year",
        "y_format": "money",
        "title": "t",
    }
    fig, text = A.make_chart(spec)
    assert fig is not None and len(fig.data) == 2 and text.startswith("Chart drawn")
    assert A.make_chart({**spec, "x": "nope"})[0] is None
    assert A.make_chart({**spec, "sql": "DELETE FROM sales"})[1].startswith("ERROR")
    pie, _ = A.make_chart(
        {**spec, "chart_type": "pie", "series": "", "sql": "SELECT bu, sum(amount) AS sales FROM sales GROUP BY 1", "x": "bu"}
    )
    assert pie is not None


def test_report_builds_pdf_and_excel(real_sales, tmp_path, monkeypatch):
    from openpyxl import load_workbook
    from pypdf import PdfReader

    from distag import ai_reports as R
    from distag.report import _chrome

    try:
        _chrome()
    except RuntimeError:
        pytest.skip("PDF export needs Google Chrome, Chromium or Microsoft Edge")
    monkeypatch.setattr(R, "OUT_DIR", tmp_path)
    sql = "SELECT bu, year, sum(amount) AS sales FROM sales GROUP BY 1, 2 ORDER BY 1, 2"
    sec = {
        "heading": "Offices",
        "text": "By year.",
        "sql": sql,
        "chart_type": "grouped_bar",
        "x": "bu",
        "y": "sales",
        "series": "year",
        "y_format": "money",
    }
    bad = {**sec, "heading": "Bad", "sql": "DROP TABLE sales", "chart_type": "none"}
    paths, msg = R.build({"title": "Test", "format": "both", "summary": "- one", "sections": [sec, bad]})
    assert {p.suffix for p in paths} == {".pdf", ".xlsx"} and "skipped" in msg
    assert len(PdfReader(str([p for p in paths if p.suffix == ".pdf"][0])).pages) >= 1
    assert load_workbook([p for p in paths if p.suffix == ".xlsx"][0]).sheetnames == ["Summary", "Offices"]
