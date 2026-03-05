.PHONY: install test run validate deploy clean

install:
	pip install -r requirements.txt

test:
	python main.py --test

validate:
	python main.py --validate

run:
	python main.py

schedule:
	python main.py --schedule --interval 6

webhook:
	uvicorn webhook_server:app --host 0.0.0.0 --port 8000

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete

lint:
	ruff check .
	black --check .

format:
	black .
	ruff check --fix .
