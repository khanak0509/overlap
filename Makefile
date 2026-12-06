API=apps/api
WEB=apps/web

.PHONY: setup models seed dev api web test lint eval snapshot demo mailpit

setup:
	cp -n .env.example .env || true
	cd $(API) && uv sync
	cd $(WEB) && pnpm install

models:
	ollama pull qwen3:8b
	ollama pull nomic-embed-text

seed:
	cd $(API) && uv run python scripts/enrich_github.py; uv run python scripts/build_db.py

seed-check:
	cd $(API) && uv run python scripts/build_db.py --check-urls

api:
	cd $(API) && uv run uvicorn app.main:app --port 8000 --reload

web:
	cd $(WEB) && pnpm dev

dev:
	$(MAKE) -j2 api web

mailpit:
	docker compose up -d mailpit

test:
	cd $(API) && uv run pytest -q
	cd $(WEB) && pnpm typecheck

lint:
	cd $(API) && uv run ruff check . && uv run ruff format --check .
	cd $(WEB) && pnpm typecheck

eval:
	cd $(API) && uv run python scripts/eval_drafts.py

snapshot:
	cd $(API) && uv run python scripts/export_snapshot.py --hide "$(HIDE)"

demo: snapshot
	cd $(WEB) && NEXT_PUBLIC_DEMO_MODE=true NEXT_OUTPUT=export pnpm build
