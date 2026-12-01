# Distag KTP take-home. One command reproduces everything from the raw workbook.
#   make all-tasks   pipeline (fresh) + forecast + insights + board pack + PDF reports + tests
#   make dashboard   live dashboard on http://localhost:8501
UV ?= uv

.PHONY: all all-tasks pipeline forecast insights boardpack reports deck test lint format dashboard dashboard-lan

all: all-tasks

all-tasks:
	$(UV) run python -m distag.run_all --fresh
	$(UV) run pytest -q

pipeline:
	$(UV) run python -m distag.pipeline

forecast:
	$(UV) run python -m distag.forecast

insights:
	$(UV) run python -m distag.insights

boardpack:
	$(UV) run python -m distag.boardpack

reports:
	$(UV) run python -m distag.report

deck:
	$(UV) run python -m distag.deck

test:
	$(UV) run pytest -q

lint:
	$(UV) run ruff check src tests app
	$(UV) run ruff format --check src tests app

format:
	$(UV) run ruff format src tests app
	$(UV) run ruff check --fix src tests app

dashboard:
	$(UV) run streamlit run app/dashboard.py

# Reachable from other machines on your local network (e.g. to present from a laptop). Not for the internet.
dashboard-lan:
	$(UV) run streamlit run app/dashboard.py --server.address 0.0.0.0
