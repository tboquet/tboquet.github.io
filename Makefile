MOSAIC := uv run --project tools/mosaic --frozen

.PHONY: check fix serve snapshot

check: ## Lint, type-check and test the fetcher; syntax-check the page scripts
	cd tools/mosaic && uv run --frozen ruff format --check . && uv run --frozen ruff check . && uv run --frozen mypy src tests && uv run --frozen pytest -q
	node --check assets/mosaic.js
	node --check assets/analytics.js
	python3 -c "import json; json.load(open('data/contributions.json'))"

fix: ## Apply ruff's fixes and formatting
	cd tools/mosaic && uv run --frozen ruff check --fix . && uv run --frozen ruff format .

serve: ## Preview at http://localhost:8000
	python3 -m http.server 8000

snapshot: ## Rebuild data/contributions.json locally (needs GITHUB_TOKEN; GITLAB_TOKEN optional)
	$(MOSAIC) mosaic fetch --out data/contributions.json --previous data/contributions.json \
		--gitlab "https://gitlab.com|tom.boquet|GITLAB_TOKEN"
	$(MOSAIC) mosaic svg data/contributions.json --out-dir .
