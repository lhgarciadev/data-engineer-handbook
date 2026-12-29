# Module 3: Spark fundamentals

The corrected solution of the course's two homeworks, with PySpark on one computer. It does not use the
Spark Docker of the course: neither homework needs Iceberg, the table format that comes with it.

## Jobs

| Job | One row per | What it answers |
|---|---|---|
| `player_matches.py` | Match and player | Kills and medals, with the playlist and the map |
| `answers.py` | Player, playlist or map | The four questions of the homework |
| `sizes.py` | None: it only measures | How much the order of the rows saves on disk |
| `actors_history_scd.py` | Actor, period without changes and snapshot | The history of module 1, in Spark |
| `user_devices_cumulated.py` | User, browser and snapshot | The active days of module 2, in Spark |

## Steps

1. The setup, and what one row is in each source.
2. The join of matches, players and medals: small tables copied to every process, and big ones split by match.
3. The four questions of the homework.
4. The order of the rows and the size on disk.
5. Two queries of modules 1 and 2 in Spark, compared with Postgres.

## The join

`player_matches.py` writes one row per match and player, with the playlist, the map, the kills and the medals. To run
it, with a folder for the result: `mise exec -- uv run python solutions/3-spark-fundamentals/player_matches.py OUT`.

To join two big tables, Spark first puts together the rows with the same key, and in a cluster they travel over the
network: that is a **shuffle**. There are two ways to avoid it. A **broadcast** copies a small table to every process, so
the big one stays where it is. **Buckets** write the big tables already split by the key.

- **The medals are added before the join.** After it, each medal would repeat the kills of its player.
- **It keeps the players of both sides.** 743 players of a match, with only 5 different names, have medals and are not in
  `match_details`: their kills are a null, because they are not known. Without medals, a player has a zero.
- **It fails if a source is empty, repeats a key, misses a number or refers to a row that does not exist.** Spark has no
  keys, and an inner join would lose those rows without an error.
- **Buckets by match need a setting to join by match and player,** `requireAllClusterKeysForCoPartition`. With its default
  value, Spark moves the rows again.
- **One shuffle stays,** after the full join. Avoiding it makes the code longer to save less than 0.1 seconds.
- **Group by `mapid`, and not by `map`.** Two maps here have no name, and three in `matches`: they would be only one.

**When not to use this:** the three files are 76 MB, so one process without Spark is enough. With Spark, the broadcast pays
from the first join: joining the medals takes half the time. It needs one side small enough to fit in the memory of each
process. Buckets pay from the second one: writing them takes 1 second more, and the join goes from 1.13 to 0.37. Most of
that comes from the 200 parts in which Spark splits a shuffle by default, too many here: with 16, it goes from 0.50 to
0.33. They are meant for tables that do not fit in one machine and are joined many times by the same key.

## The answers

`answers.py OUT`, with the folder of the job above, prints the first three places of each one:

| Question | Answer | Look at it another way |
|---|---|---|
| Who averages the most kills per game? | `gimpinator14`, 109, in only one game | `Block U`, 16.9, with 30 games or more |
| Which playlist is played the most? | `f72e0ef0…`, 9,350 matches. The data has no names for them | |
| Which map is played the most? | Breakout Arena, 8,587 matches | |
| On which map do players get the most Killing Spree medals? | Breakout Arena, 6,744 | Parallax, 0.39 per player and match, against 0.13 |

**The first question has no single answer.** 72 % of the players have one game, and the winner changes with the minimum:

| Games, at least | Players | First |
|---|---|---|
| 1 | 69,420 | `gimpinator14`, 109.0 |
| 10 | 1,115 | `Stop Shooting`, 27.2 |
| 30 | 304 | `Block U`, 16.9 |
| 50 | 155 | `STATlC`, 15.9 |
| 100 | 70 | `Reyes`, 14.1 |

Choose the minimum before looking at who wins, and say it next to the answer. 30 is only a common choice.

The minimum does not correct another thing: **the playlists are not alike.** In `355dc154…` a player makes 21.0 kills per
game, and 8.9 in all of them together. The game of `gimpinator14` and the 23 of `Stop Shooting` are from it. To compare
players, compare them inside one playlist.

**A total and a rate answer different things.** Breakout Arena has the most medals only because it is played the most: for
each player, it is the last of the 16 maps. The rate needs the right divisor. Per match, Parallax has five times as many,
but part of that is that more people play in it, 12.7 against 7.7. Per player and match, it is 3.2 times.

Nine more maps, with 2,669 matches, have no players in the data: their medals are not known, and they are not zero.

**Playlists and maps are counted in `matches`.** The join loses 4,975 matches without players, and with it Alpine would take
the second place of Empire.

## The size on disk

A Parquet file keeps each column apart. It writes each different value once, in a list called **dictionary**, and in the
rows only its number. When a number repeats in consecutive rows, it is written once, with its count: that is the part that
the order changes. `sizes.py OUT` measures it, in KB:

| Order inside each file | 16 files | 1 file |
|---|---|---|
| None, at random | 3,214 | 2,824 |
| Match, as the join leaves them | 2,965 | 2,525 |
| Player | 3,081 | 2,504 |
| Playlist, map, match | 2,870 | 2,454 |
| Map, playlist, match | 2,866 | 2,425 |
| Map, playlist, player | 2,932 | 2,428 |
| **Map, playlist, Killing Sprees, kills, medals** | **2,833** | **2,297** |

- **The hint of the homework is right: first the columns with few different values.** But against the order of the join it
  saves only 4 %, or 9 % in one file. By map and playlist, their three columns take 78 % less, and they were 5 % of the
  table. The match and the player take 84 %, most of it in their dictionaries, which no order inside a file changes.
- **Look first at which column takes the space,** and then choose the order.
- **Fewer files save more than the order:** from 16 to 1, 15 % with the order of the join. Each file repeats its
  dictionaries, and 185 KB is too small for a file.
- **`sortWithinPartitions` orders each file, and `sort` the whole table,** so it moves the rows between files. Ordering
  everything by player takes about 6,000 KB, twice as much: the rows of a match end in many files, and each one repeats
  its id.

It is the best of 21 orders tried, or 5 KB from the best in one file: not all the possible ones.

**The job does not change:** at most 0.67 MB less does not pay for one more step. In a table of terabytes that is read
every day, even 4 % can.

## Two queries in Spark

Two loads of modules 1 and 2, with the same SQL and the tables as Parquet. Each one writes a snapshot in OUT:

- `actors_history_scd.py SOURCE OUT YEAR`: the history of each actor, a row per period without changes.
- `user_devices_cumulated.py SOURCE OUT DAY`: the active days of each user and browser, from the snapshot before.

`tests/test_same_as_postgres.py` runs the SQL in Postgres and the job in Spark, and compares every row.

**The query is the easy part.** Spark took it almost as it was: only the lists, such as `ARRAY[]::date[]`, are written in
another way. What was lost, without an error, is what Postgres did around it:

| In Postgres | In Spark |
|---|---|
| The primary key and `NOT NULL` refuse a wrong row | Nothing refuses it: `check_constraints` counts before writing |
| The type of `quality_class` accepts four values | It is a text and accepts any: the job checks it |
| `DELETE` and `INSERT` in a transaction replace a snapshot | `overwrite` deletes all the snapshots, unless `partitionOverwriteMode` is `dynamic`. And then, a result without rows leaves the old ones: the job fails |
| `numeric` keeps ids up to 2^64 | `decimal(20,0)` does too. They do not fit in a `bigint`, and a `double` can mix two users |
| `7 / 2` is 3 | It is 3.5. These two queries do not divide |
| Loading an old day again rebuilds the later ones | The job loads one day: run the later ones again, in order |

**Compare all the rows, and exactly.** The same number of rows proves little, and `assertDataFrameEqual` takes as equal two
ids that differ in the last digits, unless it has `rtol=0, atol=0`.

**When to move a query to Spark:** when the data does not fit in the database, or is already in files. Here, Postgres loads
the 31 days in 0.5 seconds, and Spark in 45, with its checks.

## Limits

- **Everything was measured on one computer.** In a cluster, moving rows over the network costs more, so the figures of
  broadcast and buckets would be others.
- **11 rows of `player_matches` are a repeated player.** The file of medals has them twice, with the same medals and the
  name in other capitals, such as `Fjaxyu` and `fjaxyu`: 109 medals of 1,560,446 count twice. They are 11 of the 743
  above, and their kills are in the other row. No answer changes.
- **4,975 matches have no players,** and the course does not say why.

The evidence of each step is in pull requests 23 to 27 of this fork, and that of the repeated player in the one that adds
this section.

## Errors of the course

What to correct before using a file. The paths start at the folder of the module in the course.

| Step | Course files | Correct before using |
|---|---|---|
| 2 and 3 | `homework/homework.md` | It asks to join `match_details` and `medals_matches_players` by `match_id`: that gives 6,885,858 rows. By match and player there is still a row per medal: 1.35 million kills become 8.9, and the second most played playlist is not the right one. Aggregate before joining |
| 2 and 3 | `data/matches.csv` | 4,975 of the 24,025 matches have no players in `match_details`, and an inner join drops them: the second most played map would be Alpine, and it is Empire. Count playlists and maps in `matches` |
| 2 and 3 | `data/medals_matches_players.csv` | 4,095 rows, with 8,245 medals, are of players who are not in `match_details` for that match: an inner join loses them |
| 3 | `homework/homework.md` | The player with the most kills per game has 109, in only one game: give the answer with a minimum of games too |
| 5 | `src/jobs/` | No file calls its `main`: running a job ends without an error and does nothing |
| 5 | `src/jobs/team_vertex_job.py` | Of the rows of a repeated team, it keeps any: with those of its own test in another order, `Warriors` becomes `Bad Warriors`. In the `teams` of the course the copies are equal, so the result does not change. `main` reads `players`, and not `teams` |
| 5 | `src/jobs/players_scd_job.py` | It groups by `player_name`, which mixes two people in at least 10 names, and ignores `is_active`, as in module 1 |
| 5 | `src/tests/` | With its default options, `chispa` fails if the rows come in another order, which Spark does not guarantee. `assertDataFrameEqual`, of PySpark, does not depend on it |
| 5 | `data/events.csv`, `data/devices.csv` | They are not the tables of module 2: 404,814 events from 2021 to 2023, and there 16,830 of January 2023. To compare the two engines, read the same source in both |
