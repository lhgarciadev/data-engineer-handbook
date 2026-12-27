# What each module needs from the kit

The kit is the set of skills, hooks and checks this fork was set up with. This page says what to add before each module and
what the module can teach the kit. Everything about future modules is a forecast, made on 2026-12-27 from their files and
homework: confirm it when the module starts.

## Before each module

| Module | What it brings | Add to this repo | What it can teach the kit |
|---|---|---|---|
| 1. Dimensional modeling | SQL on Postgres: cumulative tables, SCD type 2, graph | Nothing more | How to check SQL projects, and whether a SQL modeling skill is worth it |
| 2. Fact modeling | SQL on Postgres: deduplication, date lists as bits, monthly arrays loaded day by day | Nothing more | Whether the same rules serve a second module: grain, safe rerun, late day |
| 3. Spark | PySpark jobs, bucketed joins, tests with invented data. Two SQL queries move to Spark | `spark-`, `python-` and `project-structure-data-engineering`; `quality-check`, types and coverage for the Python | How to check that two engines give the same rows. Whether the Spark skill helps |
| 4. Flink | A streaming job with sessions by IP address and host, and a `.env` | `data-engineering`, because it joins several components; `security-and-hardening`, for credentials and IP addresses | The kit has nothing for streaming: late events, state, restarts |
| 4. Analytical patterns | SQL: state changes, `GROUPING SETS`, windows. Uses the tables of module 1 | Nothing more | Whether tests of module 1 protect a later consumer |
| 5. KPIs and experiments | A written design of three experiments, and a small Python server | Nothing for the document. The Python checks if the server changes | Whether the kit needs a guide for metrics and experiments |
| 6. Data impact | Two dashboards, published in Tableau Public | A review of the data before publishing: it is public | How to check a dashboard, which has no code to test |
| 6. Pipeline maintenance | Owners, on-call and runbooks, in writing | Nothing more | Whether a runbook template belongs in the kit |

## Found so far

| Found in | What | Where it goes |
|---|---|---|
| Setup | The checks of the kit are ready for Python, not for SQL. Here: SQLFluff, and tests on a real database inside a transaction that is undone | Candidate for a SQL template. Decide at the end of module 1 |
| Setup | No skill covers modeling in SQL: grain, SCD, cumulative tables | Candidate for a skill. Decide after module 2, with two modules of evidence |
| Setup | In a fork, `gh` can send PRs and issues to the original repo. The hook only stops pushes | Candidate for the kit's route of an existing repo |
| Setup | Course SQL can run without errors and be wrong: 10,928 of 12,869 classifications | Stays here. The kit already asks for tests that tell the right logic from the simple mistake |
| Setup | Failures of the hooks and the guard | Reported to the kit |

## How a finding improves the kit

1. **Note it here when it happens,** in one row, with the evidence.
2. **At the end of the module, decide each candidate:** it goes to the kit, it stays here, or it waits for more evidence. It
   goes to the kit only if it helps other projects.
3. **To the kit, an issue first,** anonymous and after a person approves it. This repo does not link to it.
4. **Update the forecast** of the next module, and remove what turned out not to be needed.
