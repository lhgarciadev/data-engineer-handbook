# Module 3: Spark fundamentals

In progress. The solution of the course's two homeworks, with PySpark on one computer. It does not use the Docker of the
course: neither homework needs Iceberg, the table format that comes with it.

## Steps

1. The setup, and what one row is in each source.
2. The join of matches, players and medals: small tables copied to every process, and big ones split by match.
3. The four questions of the homework.
4. The order of the rows and the size on disk.
5. Two queries of modules 1 and 2 in Spark, compared with Postgres.

## Errors of the course

What to correct before using a file. The paths start at the folder of the module in the course.

| Step | Course files | Correct before using |
|---|---|---|
| 2 and 3 | `homework/homework.md` | It asks to join `match_details` and `medals_matches_players` by `match_id`: that gives 6,885,858 rows. By match and player there is still a row per medal: 1.35 million kills become 8.9, and the second most played playlist and map are not the right ones. Aggregate before joining |
| 3 | `homework/homework.md` | The player with the most kills per game has 109, in only one game: give the answer with a minimum of games too |
| 5 | `src/jobs/team_vertex_job.py` | Of the rows of a repeated team, it keeps any: with the input in another order, `Warriors` becomes `Bad Warriors`. `main` reads `players`, and not `teams` |
| 5 | `src/jobs/players_scd_job.py` | It groups by `player_name`, which mixes two people in at least 10 names, and ignores `is_active`, as in module 1 |
| 5 | `src/tests/` | `chispa` fails if the rows come in another order, which Spark does not guarantee: `assertDataFrameEqual`, of PySpark, does not depend on it |
