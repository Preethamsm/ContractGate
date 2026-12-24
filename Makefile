test:
	python -m ruff check .
	python -m ruff format --check .
	python -m pytest -q
datagen:
	python -m datagen.generate
schema:
	docker compose exec -T db psql -U contractgate -d contractgate -v ON_ERROR_STOP=1 <db/schema.sql
