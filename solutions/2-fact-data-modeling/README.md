# Module 2: fact data modeling

The corrected solution of the course's homework, in PostgreSQL 14: how to count what happened without counting it twice,
and how to answer about a month without reading every event again. This page says what each table holds, why it was built
this way and what it does not solve.

Three terms: a **fact** is something that happened, such as a visit or a player in a game. A **snapshot** is the history
until one day, so a query must always filter by one. A **reduced** fact keeps a whole month in one row, with an array
where each position is a day.

`events` has one row per visit to a page, also called a **hit**, and `devices` has the browser of each device.
`game_details` has the numbers of each player in each game.

## Tables

| Table | One row per | Load |
|---|---|---|
| `game_details_deduped` | Player and game, whether they played or not | `load_game_details_deduped()` |
| `user_devices_cumulated` | User, browser and snapshot, with the list of active days | `load_user_devices_cumulated(day)` |
| `user_devices_datelist_int`, a view | The same, with the last 32 days as bits | None |
| `hosts_cumulated` | Host and snapshot, with the list of active days | `load_hosts_cumulated(day)` |
| `host_activity_reduced` | Month and host, with the hits and the unique visitors of each day | `load_host_activity_reduced(day)` |

Each one is in the file with its name, and its load in `load_*.sql`. `backfill_*.sql` empties a table and loads every day.

## Decisions

- **Exact copies are removed, and contradictions are not hidden.** `events` and `devices` have every row twice, and
  `game_details` has 289 players of a game with two rows. Seven of those contradict each other: the row that stays was
  chosen by hand, and a new contradiction makes the load fail. Only one of the seven is proven, by the totals of `games`.
- **The question decides the filter.** 1,524 of the 8,415 events have no user. They say nothing about which days a user
  came, so the table of users leaves them out. They are activity of the host, so the tables of hosts count them: without them, one
  host would lose two days.
- **An active user is not lost for lack of a device.** 32 events have a user and no device. They go under the browser
  `unknown`: an inner join with `devices` would lose 4 users.
- **A load fails without its data.** An empty day, a device that is not in `devices` or a missing previous snapshot would
  give a wrong history without an error. 2023-01-20 has no events from any host, and it is accepted by its name.
- **Two ways to add a day.** The cumulated tables add it to the snapshot before, so they load in order, and reloading an old
  day rebuilds the later ones. The reduced one writes it in its position, so any order works and a reload only changes
  that day.
- **A zero is not a null.** In `host_activity_reduced`, a null is a day not loaded, and a zero is a loaded day without hits,
  or without visitors: a day with only events without a user has hits and zero visitors.
- **`user_id` is `numeric`.** As `BIGINT`, 726 of the 1,431 users do not fit.

## Known limits

- **Almost half of the users seem to be bots.** For 692 of the 1,431, the name of some browser contains bot, crawl or
  spider. Those browsers make 3,474 of the 8,415 events. Nothing here filters them: do it if the question is about people.
- **Two users could share an id.** The ids seem to be rounded: none has more than 17 significant digits, and 1,194 end in
  three zeros. The original value is not in the source.
- **A missing day is not always a day without visits.** The source has no events from 2023-01-19 20:55 to 2023-01-21
  23:34. The 19th is incomplete, and the 21st has less than half an hour: its low numbers and its zero say little.
- **Unique visitors cannot be added.** For `www.zachwilson.tech`, the days add up to 2,008, and the month has 961 different
  users. For a total, read the events.
- **A day loaded before it ends stays incomplete** until someone loads it again.
- **A backfill does not notice that the first or the last day is lost,** because it takes the range from the source.

## When not to use this

At this size, a query on the events is enough, and it cannot be out of date: the users of the last week, or the hits by
host and day, take about 10 milliseconds. The cumulated tables are worth it when reading the events of a month is slow or
expensive. Even then, the snapshots have a cost: the 31 of January keep 43,645 dates, and one row per user, browser and day
would be 2,759. Keep the ones that someone reads, and the last one, which the next load needs.

The bits do not make a query faster here. They help with many more users, or to combine the browsers of a user: use
`BIT_OR`, because adding their counts repeats the days with two browsers.

The evidence of each step is in pull requests 13 to 17 of this fork, and that of the first two limits in the one that adds
this page.

## Errors of the course

What to correct before using a file. The paths start at the folder of the module in the course.

The steps are the eight queries of `homework/homework.md`. The queries of `lecture-lab/` are the model for them.

| Step | Homework | Correct before using |
|---|---|---|
| 1. Deduplicate `game_details` | 1 | 289 players of a game have two rows. `SELECT DISTINCT *` leaves 27 of them: 20 differ in the spaces of `comment`, and 7 contradict each other |
| 2. Active days by user and browser | 2 and 3 | `user_id` as `BIGINT` fails: 726 of the 1,431 users do not fit. `event_time` is text, so `DATE_TRUNC` fails. `user_cumulated_populate.sql` uses March 2023, and `events` only has January. Joining `events` with `devices` as they are gives each row 4 times, and drops the 84 events without a device: 4 users would disappear |
| 3. The days as bits | 4 | `POW(2, 32 - days_since)` loses the day of the snapshot, which needs a bit 33: it is `31 - days_since` |
| 4. Active days by host | 5 and 6 | There are no events from 2023-01-19 20:55 to 2023-01-21 23:34: a day without data is not a day without visits |
| 5. Monthly arrays by host | 7 and 8 | In `array_metrics_analysis.sql`, a rerun adds the day again, and a skipped day moves the later ones one place. In `generate_monthly_array_metrics.sql`, a day without visits deletes `first_found_date` |
