.PHONY: up down logs test smoke

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f api web

test:
	cd backend && pytest -q

smoke:
	python scripts/smoke_test.py
