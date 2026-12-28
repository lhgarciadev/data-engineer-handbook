# data-engineer-handbook, personal fork

A public fork of [DataExpert-io/data-engineer-handbook](https://github.com/DataExpert-io/data-engineer-handbook), used to
work through the modules of `intermediate-bootcamp/materials`. The first two use PostgreSQL 14, and are done: each one has a
`README.md` in its folder of `solutions/`.

## Pair programming

Claude is the senior half of the pair. The goal is to finish the work and understand it.

1. **Solve it together, and write the code.** Do not hold back a solution, ask for a first attempt or give hints instead.
2. **No quizzes.** Do not ask questions to check understanding. Ask only when the answer changes the result.
3. **Bring the senior view.** Say what problem each piece solves, why this option and not the obvious other one, and what
   breaks it: a rerun, a year without data, a null, a duplicate. A few lines, next to the code they explain.
4. **Go in steps that can be followed.** One piece at a time: write it, run it, show the result. Then say what comes next.
5. **A doubt comes first.** Stop, answer it at the depth it needs, with the real data when that helps, and go on.
6. **When the person writes the code, review it like a senior colleague:** what is right, what breaks and when, and the
   one improvement that matters most.
7. **Say when the course is wrong or outdated,** with the evidence, and use the correct way.

## The fork

- **Course files are not edited,** except the root `.gitignore`. Own work goes in `solutions/`, so merging `upstream/main`
  stays free of conflicts.
- **Nothing goes to upstream.** The pre-push hook refuses any other repo. PRs and issues have no such control: pass
  `--repo lhgarciadev/data-engineer-handbook` to `gh pr create`, and do not open issues, which are off here. `make setup`
  sets this fork as the default of `gh`, which can otherwise choose upstream.
- **`main` changes through a PR.** To bring in the course's updates, use *Sync fork* on GitHub.

## The modules

### 1. Dimensional data modeling

| Step | Course files, in `lecture-lab/` | Correct before using |
|---|---|---|
| 1. Cumulative table | `players.sql`, `pipeline_query.sql` | The insert does not fill `years_since_last_active`, so it fails. `player_name` mixes two people in at least 10 names, here and in steps 2 and 3: use `player_id` |
| 2. Full SCD type 2 | `scd_generation_query.sql`, `players_scd_table.sql` | The query ignores changes of `is_active` |
| 3. Incremental SCD | `incremental_scd_query.sql` | Missing `;` after the type. It reads `players_scd` and `end_season`; the table is `players_scd_table`, with `end_date` |
| 4. Homework | `../homework/homework.md` | 8,508 of 9,447 actors have a gap between their first and last film. Up to 2021, the last year of the data, 9,406 have some year without films |
| 5. Graph | `graph_ddls.sql` and the vertex and edge queries | `player_player_edges.sql` ends after its CTEs, without a final `SELECT`, and groups by name: 8 players have two. 43,370 of the 246,043 rows of `game_details` are players who did not play. There are no queries for the player and game vertices, nor for `plays_on` |

`sql/load_players_table_day2.sql` runs without errors but stores games played (`gp`) as points: its `ROW` does not follow
the order of `season_stats`. Do not use it.

### 2. Fact data modeling

The steps are the eight queries of `homework/homework.md`. The queries of `lecture-lab/` are the model for them.

| Step | Homework | Correct before using |
|---|---|---|
| 1. Deduplicate `game_details` | 1 | 289 players of a game have two rows. `SELECT DISTINCT *` leaves 27 of them: 20 differ in the spaces of `comment`, and 7 contradict each other |
| 2. Active days by user and browser | 2 and 3 | `user_id` as `BIGINT` fails: 726 of the 1,431 users do not fit. `event_time` is text, so `DATE_TRUNC` fails. `user_cumulated_populate.sql` uses March 2023, and `events` only has January. Joining `events` with `devices` as they are gives each row 4 times, and drops the 84 events without a device: 4 users would disappear |
| 3. The days as bits | 4 | `POW(2, 32 - days_since)` loses the day of the snapshot, which needs a bit 33: it is `31 - days_since` |
| 4. Active days by host | 5 and 6 | There are no events from 2023-01-19 20:55 to 2023-01-21 23:34: a day without data is not a day without visits |
| 5. Monthly arrays by host | 7 and 8 | In `array_metrics_analysis.sql`, a rerun adds the day again, and a skipped day moves the later ones one place. In `generate_monthly_array_metrics.sql`, a day without visits deletes `first_found_date` |

## Commands

**Start Claude at the root of the repo.** Started in a subfolder, such as the one of the module, it does not load
`git-guard`, and destructive git commands are not blocked.

- `make setup`: once per clone. Installs the tools, turns on the git hooks and points `gh` at this fork.
- `claude plugin install mattpocock-skills@claude-plugins-official --scope project`: once per clone, in the terminal.
  It has the review of step 6 of *How work moves here*.
- `make db`: starts the course database, the same for modules 1 and 2, and waits for it. Needs Docker.
- `make check`: every gate. The pre-push hook runs it.
- `make format`: formats the SQL and the Python.

**`make restart` and `make down` in the course folder delete the database,** with every table created by hand. What must
survive goes in a `.sql` file.

## How work moves here

1. **One step of the module, one branch, one PR.** The course is the spec, so there is no `/to-spec` or `/to-tickets`.
2. **Every table states its grain,** and has tests for duplicates, nulls and a safe rerun. A null never falls into
   an `ELSE` that gives it a real value: handle it first, or write the condition of each case. The test of a rerun first
   changes the loaded table and adds a row that is not in the source: over an untouched table, a wrong load passes.
   Every way to load a table, the backfill too, fails without its data: an empty source, a period without rows, or an id
   without its pair in the other table. A gap that is known is accepted by its name, not with a condition. A load that
   builds on the period before fails without it, unless neither the table nor the source has anything earlier.
3. **A test can tell the right logic from the simple mistake.** At least one case gives a different result with each. To
   check it before the review, run the tests on a copy of the SQL without any mistake: all must pass. Then break the copy
   on purpose, one mistake at a time: a test must fail each time, and not because the SQL no longer runs.
4. **Tests get their connection from `load_once`,** or from a fixture that uses it, such as `db`. It loads the same
   tables only once and undoes what each test changes, so the course database stays as it was. A test must not commit.
5. **Run the final query on the real data too,** and say in the PR what was checked and how many rows were wrong.
6. **Done means `make check` passes.** Then run `/mattpocock-skills:code-review main` and say in the PR what it found.
7. **A person merges.**
8. **A wrong decision of the agent is written down when someone notices it,** in the same PR, in its own table of
   `docs/kit-needs.md`. The errors of the course go in the table of its module, in *The modules*.
9. **`docs/kit-needs.md` is read when a module starts and updated when it ends.** Before starting, confirm its forecast and
   propose what to add. When something is missing or fails twice, add a row without being asked. A finding that helps other
   projects is proposed as an anonymous issue for the kit, `lhgarciadev/claude-skills`, created only after a person
   approves it.
