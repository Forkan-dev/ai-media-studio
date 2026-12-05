# Framewise: one place to run everything. `make dev` starts the app; Ctrl+C stops it all.
COMFY_DIR ?= $(HOME)/AI/ComfyUI

.PHONY: dev api bff web comfy worker migrate test

dev: ## API + BFF + UI together (the worker starts by itself when there is work)
	@trap "kill 0" INT TERM EXIT; \
	(cd backend && uv run dev 2>&1 | awk '{print "\033[36m[api]\033[0m " $$0; fflush()}') & \
	(cd bff && uv run dev 2>&1 | awk '{print "\033[35m[bff]\033[0m " $$0; fflush()}') & \
	(cd frontend && npm run dev 2>&1 | awk '{print "\033[33m[web]\033[0m " $$0; fflush()}') & \
	wait

api: ## system API on :8001
	cd backend && uv run dev

bff: ## BFF on :8000
	cd bff && uv run dev

web: ## UI on :5173
	cd frontend && npm run dev

comfy: ## ComfyUI on :8188 (Studio images only)
	cd $(COMFY_DIR) && .venv/bin/python main.py --listen 127.0.0.1 --port 8188

worker: ## the worker in this terminal (normally it starts by itself)
	cd backend && uv run python -m app.worker

migrate: ## apply database migrations
	cd backend && uv run alembic upgrade head

test: ## all backend tests
	cd backend && uv run pytest -q
