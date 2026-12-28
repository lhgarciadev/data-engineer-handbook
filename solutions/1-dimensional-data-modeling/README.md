# Module 1: dimensional data modeling

The corrected solution of the course's module, in PostgreSQL 14: how to keep the history of an entity, and what breaks
when the past changes. This page says what each table holds, why it was built this way and what it does not solve.

## Tables

| Table | One row per | Load |
|---|---|---|
| `players` | Player and season, from the first one on, whether they played or not | `load_players(season)` |
| `players_scd` | Player, period with the same class and activity, and snapshot | `load_players_scd(season)`, or `_incremental` |
| `actors` | Actor and year, from the first film on, with or without films | `load_actors(year)` |
| `actors_history_scd` | Actor, period with the same class and activity, and snapshot | `load_actors_history_scd(year)`, or `_incremental` |
| `vertices` | Player, team or game | `load_graph()` |
| `edges` | Pair of vertices and relation | `load_graph()` |

Each table has its own file, and each load has one named `load_*.sql`. `backfill_players.sql` and `backfill_actors.sql`
load every year in order.

## Decisions

- **A load replaces its part in one transaction.** Running it again gives the same rows.
- **A doubtful load fails.** A missing year, a skipped year or a null stops it. The course's logic would show every player
  as inactive, or as new.
- **Reloading an old year rebuilds the later ones** in `players` and `actors`, because each year is built from the one
  before it. The SCD and the graph must be loaded again.
- **The full SCD load is the default.** The incremental one cannot tell a correction from a change: after correcting a
  player's 2002, it shows a change in 2022. At this size it saves less than a second.
- **The key is an id, not a name.** Ten names in `player_seasons` belong to two people. That source has no id, so
  `player_id` joins name, draft year and college. Its limits are in `players.sql`.
- **Only players with minutes are in the graph.** The other 43,370 of the 246,043 rows of `game_details` did not play.
- **Averages use `NUMERIC`.** As `REAL`, 58 of 105,026 actor-years get the wrong class.

## Known limits

- **`players.height` is the first one recorded, not the current one.** The source has more than one for 452 of the 2,501
  people. The loads keep the first value of every descriptive column, and height is the one that changes. It does not
  affect the class or the periods.
- **The graph seems to count preseason games.** They are 510 of the 9,384 games, judging by the first digit of `game_id`
  and the dates. For example, 3 of the 32 games between Stephen Curry and LeBron James. Filter them if the question is
  about official games.
- **Keeping every snapshot costs more than it saves.** One snapshot of `actors_history_scd` has 52 % fewer rows than
  `actors`. All 52 together have nine times more: 2,238,682 against 249,082. Keep only the ones that someone reads.

## When not to use this

At this size, a query on the source answers most questions, and it cannot be out of date. A cumulative table is worth it
when reading the whole history again is slow or expensive. Periods are worth it when they last: here they save 80 % of the
rows for players, who retire once, and 52 % for actors, who stop and come back.

The evidence of each step is in pull requests 4 to 9 of this fork.
