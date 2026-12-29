.DEFAULT_GOAL := help
MODULE := intermediate-bootcamp/materials/1-dimensional-data-modeling
COMPOSE := docker compose --project-directory $(MODULE) -f $(MODULE)/docker-compose.yml
UV := uv run --locked
SPARK := solutions/3-spark-fundamentals

.PHONY: help setup db check break format lint lint-python lint-sql types test test-postgres test-spark secrets shell

help: ## List the commands
	@grep -hE '^[a-z]+:.*##' $(MAKEFILE_LIST) | sed -E 's/:.*## /\t/' | expand -t 14

setup: ## Install the tools and turn on the git hooks
	mise install
	uv sync --locked
	git config core.hooksPath .githooks
	gh repo set-default lhgarciadev/data-engineer-handbook

db: ## Start the course database and wait for it
	@test -f $(MODULE)/.env || cp $(MODULE)/example.env $(MODULE)/.env
	@$(COMPOSE) up -d postgres
	@for i in $$(seq 120); do \
		$(COMPOSE) exec -T postgres pg_isready -q -h 127.0.0.1 && exit 0; sleep 1; \
	done; echo "The database did not start: see 'docker logs my-postgres-container'" >&2; exit 1

check: ## Run every gate, in parallel
	@$(MAKE) --no-print-directory -j4 --output-sync=target lint test secrets shell

break: db ## Break the code on purpose, with LIST=file, to see if the tests notice
	mise exec -- $(UV) python solutions/break_on_purpose.py $(LIST)

format: ## Format the SQL and the Python
	$(UV) ruff format solutions
	$(UV) sqlfluff fix solutions
	$(UV) ruff check --fix solutions

lint: lint-python lint-sql types

lint-python:
	$(UV) ruff format --check solutions
	$(UV) ruff check solutions

types:
	$(UV) mypy

lint-sql:
	$(UV) sqlfluff lint solutions

test: test-postgres test-spark

test-postgres: db
	$(UV) pytest -q --ignore=$(SPARK)

# With mise, which gives Java to Spark. In three processes, each with its own Spark, to finish sooner: loadfile keeps the
# tests of a file together.
test-spark: db
	mise exec -- $(UV) pytest -q -n 3 --dist loadfile --cov=$(SPARK) --cov-fail-under=80 $(SPARK)

# Only this fork's own commits: the course's history is not ours to fix.
secrets:
	mise exec -- betterleaks git --redact --revision=origin/main..HEAD .

shell:
	mise exec -- shellcheck .githooks/*
