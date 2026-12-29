# Module 1: dimensional data modeling

The corrected solution of the course's module, in PostgreSQL 14: how to keep the history of an entity, and what breaks
when the past changes. This page says what each table holds, why it was built this way and what it does not solve.

Three terms: the **class** groups players by points and actors by the rating of their films, from `bad` to `star`. An
**SCD**, slowly changing dimension, keeps one row per period without changes. A **snapshot** is that history as it was
known in one year, so a query must always filter by one.

## Tables

| Table | One row per | Load |
|---|---|---|
| `players` | Player and season, from the first one on, whether they played or not | `load_players(season)` |
| `players_scd` | Player, period with the same class and activity, and snapshot | `load_players_scd(season)` or `load_players_scd_incremental(season)` |
| `actors` | Actor and year, from the first film on, with or without films | `load_actors(year)` |
| `actors_history_scd` | Actor, period with the same class and activity, and snapshot | `load_actors_history_scd(year)` or `load_actors_history_scd_incremental(year)` |
| `vertices` | Player, team or game | `load_graph()` |
| `edges` | Pair of vertices and relation | `load_graph()` |

The tables are in the files with their name, and the graph in `graph.sql`. Each load is in `load_*.sql`.
`backfill_players.sql` and `backfill_actors.sql` load every year in order.

## Decisions

- **A load replaces its part in one transaction.** Running it again gives the same rows.
- **A load fails if its year has not arrived, or if the year it builds on is missing.** The course's logic would show
  every player as inactive, or as new. A null in a key or in the class fails too. Two nulls do not: a film without year is
  left out, and a film without rating does not count in the average. The source has neither, and a test checks it.
- **Reloading an old year rebuilds the later ones** in `players` and `actors`, because each year is built from the one
  before it. Their SCD must be loaded again after that. The graph does not depend on them.
- **Prefer the full SCD load.** The incremental one cannot tell a correction from a change. After changing the class of the
  428 players of 2002, the incremental load of 2022 showed a false change for 67 and kept the old periods of the other
  361, without an error. At this size it saves about a second at most.
- **The key is an id, not a name.** At least 10 names in `player_seasons` belong to two people. That source has no id, so
  `player_id` joins name, draft year and college. Its limits are in `players.sql`.
- **Only players with minutes are in the graph.** The other 43,370 of the 246,043 rows of `game_details` did not play.
- **The average rating uses `NUMERIC`.** As `REAL`, 58 of 105,026 actor-years get the wrong class.

## Known limits

- **`players.height` is the first one recorded, not the current one.** The source has more than one for 452 of the 2,501
  people. The loads keep the first value of every descriptive column, and height is the one that changes. It does not
  affect the class or the periods.
- **The graph seems to count preseason games.** They are 510 of the 9,384 games, judging by the first digit of `game_id`
  and the dates. For example, 3 of the 32 games between Stephen Curry and LeBron James. Filter them if the question is
  about official games.
- **Keeping every snapshot costs more than it saves.** One snapshot of `actors_history_scd` has 52 % fewer rows than
  `actors`. All 52 together have nine times as many: 2,238,682 against 249,082. Keep the ones that someone reads, and the
  last one if the next load is incremental.

## When not to use this

At this size, a query on the source answers most questions, and it cannot be out of date. A cumulative table is worth it
when reading the whole history again is slow or expensive. Periods are worth it when they last. Here they last 5.1 years on
average for players and 2.1 for actors, so one snapshot saves 80 % and 52 % of the rows.

The evidence of each step is in pull requests 4 to 9 of this fork, and that of the limits in the one that adds this page.

## Errors of the course

What to correct before using a file. The paths of the table start at `lecture-lab/`, and the
others at the folder of the module in the course.

| Step | Course files, in `lecture-lab/` | Correct before using |
|---|---|---|
| 1. Cumulative table | `players.sql`, `pipeline_query.sql` | The insert does not fill `years_since_last_active`, so it fails. `player_name` mixes two people in at least 10 names, here and in steps 2 and 3: use `player_id` |
| 2. Full SCD type 2 | `scd_generation_query.sql`, `players_scd_table.sql` | The query ignores changes of `is_active` |
| 3. Incremental SCD | `incremental_scd_query.sql` | Missing `;` after the type. It reads `players_scd` and `end_season`; the table is `players_scd_table`, with `end_date` |
| 4. Homework | `../homework/homework.md` | 8,508 of 9,447 actors have a gap between their first and last film. Up to 2021, the last year of the data, 9,406 have some year without films |
| 5. Graph | `graph_ddls.sql` and the vertex and edge queries | `player_player_edges.sql` ends after its CTEs, without a final `SELECT`, and groups by name: 8 players have two. 43,370 of the 246,043 rows of `game_details` are players who did not play. There are no queries for the player and game vertices, nor for `plays_on` |

`sql/load_players_table_day2.sql` runs without errors but stores games played (`gp`) as points: its `ROW` does not follow
the order of `season_stats`. Do not use it.
