.PHONY: setup app data experiment test eval

setup:        ## create .venv and install everything
	python3 -m venv .venv
	.venv/bin/pip install -q -r requirements-dev.txt

app:          ## open the dashboard (uses the tables already in data/marts)
	.venv/bin/streamlit run app.py

data:         ## download the raw data (1.8 GB) and rebuild every table
	.venv/bin/python -m pipeline.download
	.venv/bin/python -m pipeline.build

experiment:   ## analyse the email test again (needs the file from make data)
	.venv/bin/python -m experiment.analyse

test:         ## run the tests and the style check
	.venv/bin/ruff check .
	.venv/bin/python -m pytest -q

eval:         ## score the assistant (needs Ollama running)
	.venv/bin/python -m assistant.evaluate
