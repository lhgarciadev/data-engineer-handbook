# What each module needs from the kit

The kit is the set of skills, hooks and checks this fork was set up with. This page says what to add before each module and
what the module can teach the kit, and keeps the wrong decisions of the agent. Modules 1 to 3 are done. Everything about
future modules is a forecast, made on 2026-12-27 from their files and homework:
confirm it when the module starts.

## Before each module

| Module | What it brings | Add to this repo | What it can teach the kit |
|---|---|---|---|
| 1. Dimensional modeling, done | SQL on Postgres: cumulative tables, SCD type 2, graph | Nothing was missing | How to check and test SQL on Postgres. The kit decided against a template: other projects test their SQL in other ways. The one of this repo stays here |
| 2. Fact modeling, done | SQL on Postgres: deduplication, date lists as bits, monthly arrays loaded day by day | `load_once` moved to `solutions/conftest.py`, to share it. Nothing else was missing | The same rules served: grain, safe rerun, late day. Three new ones were needed, in `CODING_STANDARDS.md` |
| 3. Spark, done | PySpark jobs, joins with buckets, tests with invented data, and two SQL queries moved to Spark | Java in `mise.toml`, and for the Python, types with mypy, coverage of 80 % and complexity with Ruff: enough for these jobs, so `quality-check` was not added | The Spark skill served for its first question, if one machine is enough: here it is. How to move a query to another engine: the kit has it as a proposal |
| 4. Flink | A streaming job with sessions by IP address and host, and a `.env` | `data-engineering`, because it joins several components; `security-and-hardening`, for credentials and IP addresses | The kit has nothing for streaming: late events, state, restarts |
| 4. Analytical patterns | SQL: state changes, `GROUPING SETS`, windows. Uses the tables of module 1 | Nothing more | Whether tests of module 1 protect a later consumer |
| 5. KPIs and experiments | A written design of three experiments, and a small Python server | Nothing for the document. The Python checks if the server changes | Whether the kit needs a guide for metrics and experiments |
| 6. Data impact | Two dashboards, published in Tableau Public | A review of the data before publishing: it is public | How to check a dashboard, which has no code to test |
| 6. Pipeline maintenance | Owners, on-call and runbooks, in writing | Nothing more | Whether a runbook template belongs in the kit |

## Found so far

Only what an issue of the kit does not have yet.

| Found in | What | Where it goes |
|---|---|---|
| Modules 1 to 3 | Breaking the code on purpose does not replace the review, which found something in every PR with code. In steps 2 to 5 of module 3, the tests caught 73 of 78 mistakes, and the two that came back with their rule, a null and a load without data, were checks that nobody had written: there was nothing to break. The agent had read both rules in the same session | The first part is in the kit. **The second stays here,** in the tests of `CODING_STANDARDS.md`. If it works in the next module, it is proposed |
| Setup | No skill covers modeling in SQL: grain, SCD, cumulative tables | **Not a skill,** decided after module 2. [`data-engineering-skills`](https://github.com/lhgarciadev/data-engineering-skills) had one for SQL and one for modeling, retired on 2026-12-24. Its [evaluation](https://github.com/lhgarciadev/data-engineering-skills/blob/main/tests/baseline/2026-12-evaluacion-completa.md) of that day found no wrong decision in 54 cases without them. Those were separate questions, not a whole project. What can go there is a short rule: see *Wrong decisions of the agent*. In module 2, the mistake that already had a rule did not come back. Two that were only noted did, and so did the weak test of a rerun, which nobody had noted. The three have a rule now. In module 3, the load without data came back with it, and so did the null: they are candidates. The other two wait |
| Module 1 | What to ask before modeling, because each one gave wrong rows without an error: what a row means (43,370 rows of `game_details` are players who did not play), who identifies a person (at least 10 names are two people, and 8 people have two names), and the types (an average as `REAL` misses the limit in 58 cases). In module 2: ids that do not fit in their type and seem rounded, almost half of the users who seem to be bots, and 50 hours without any event | **Stays here,** in the page of each module. In both, the agent asked it without a rule, and it is the data that answers |
| Module 1 | What to ask of a load: a rerun replaces only its part, missing data fails, no `ELSE` hides a null, and an incremental load is compared with the full one. In module 2: a known gap is accepted by its name, and a zero is not a null | **Stays here,** in `CODING_STANDARDS.md` |
| Setup | Course SQL can run without errors and be wrong: 10,928 of 12,869 classifications | Stays here. The kit already asks for tests that tell the right logic from the simple mistake |

## Wrong decisions of the agent

Only what the agent decided wrong in its own code, not the errors of the course. One row for each kind of mistake: when it
happens again, add the place to its row. The rows of module 1 were taken from its PRs afterwards.

| Mistake | Where | Right decision | Who noticed |
|---|---|---|---|
| A null got a real value | **Four times.** `players` and `actors`: without points or ratings, the class was `bad`. After correcting both, the graph: without a result, the visitor won. With the rule already written, but with only an `ELSE` as its example, `player_matches`: a medal without its count gave zero medals, in a `COALESCE` | Write the condition of each case. Now in `CODING_STANDARDS.md` | The review of `actors`. That of `players` had missed it, so it was already merged. The graph and `player_matches` were corrected before their merge. **It came back with its rule, so it is a candidate** |
| A load accepted a source without data | **Three times.** In the graph. Then in `user_devices_cumulated`, in three ways: a lost day passed if there were later ones, the backfill emptied the table without events, and without `devices` every browser was `unknown`. With the rule already written, the same load in Spark: a first day without users left the old rows | Fail, so the rerun leaves what was there. Accept a known gap by its name. Now in `CODING_STANDARDS.md` | The review, before the merge each time. **It came back with its rule, so it is a candidate** |
| The guard against skipped periods did not see all of them | **Twice.** In `players` it looked at the source, not at what is loaded: a season could be skipped when the source no longer had the old ones. In `user_devices_cumulated` and `hosts_cumulated` it only looked at the last day loaded: a day could be skipped before the first one. `players` and `actors` still have this second case, which needs years older than the first one loaded to arrive later: their source is complete | Require the period just before, unless neither the table nor the source has anything earlier. Now in `CODING_STANDARDS.md` | The review. That of `user_devices_cumulated` had missed it, so it was already merged |
| The test of a rerun passed with a wrong load, because it ran over an untouched table | **Three times.** The incremental SCD of `players`, the snapshots of both SCD, and `game_details_deduped` in module 2 | Change the table and add a row that is not in the source before the rerun. Now in `CODING_STANDARDS.md` | The review. That of `players_scd` had missed part of it, so it was already merged |
| A conclusion said more than its evidence | **Four times.** In `game_details_deduped`, the total of a team was given as the reason for seven rows, and it only decides one. In module 3: buckets did not pay, measured with settings that the job does not use; a map gave five times as many medals, per match and not per player; and the best order on disk was the best of only 6 | Measure with the settings of the job, compare groups that are alike, and say how many options were tried. Now in `CODING_STANDARDS.md` | The review, before the merge each time |
| A known gap was skipped without looking if its data had arrived | Once, in the backfill of `host_activity_reduced`: the events of 2023-01-20 would have been left out without an error | Accept the gap by its name, and only while it is empty | The review, before the merge |
| Any failure of a test counted as noticing the mistake planted in the code | **Twice.** In the script of module 2, with a test that already failed and with invalid SQL. In the first version of `make break`, with invalid SQL of other types | `make break` stops if the tests do not pass before, and tells apart every error of invalid SQL by its Postgres class | A repeated run, and the review before the merge |
| `DISTINCT ON` hid a contradiction | Once, in the graph: of two different rows for a player and game, one was lost | Use `DISTINCT` and let the key refuse the second row | The review, before the merge |

**When a mistake happens twice, it gets a rule in `CODING_STANDARDS.md`.** If it happens again with that rule, or in
another project, it is a candidate for a short rule in `data-engineering-skills`, which asks for a case that fails without
it.

## How a finding improves the kit

1. **Note it here when it happens,** in one row, with the evidence.
2. **At the end of the module, decide each candidate:** it goes to the kit, it stays here, or it waits for more evidence. It
   goes to the kit only if it helps other projects.
3. **To the kit, an issue first,** anonymous and after a person approves it. This repo does not link to it.
   Then remove its row from here.
4. **Update the forecast** of the next module, and remove what turned out not to be needed.
