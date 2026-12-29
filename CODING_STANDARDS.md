# Coding standards

For the work in `solutions/`: read it before writing a table, a load, a test or a conclusion, and check the change against
it in the review. Format and lint are not here: `make check` has them.

## Tables and loads

- **Every table states its grain,** and its key enforces it.
- **A null is handled first,** or each case has its own condition. It never falls into an `ELSE` or a `COALESCE` that gives
  it a real value: that is only for a row that the other table does not have.
- **Running a load again gives the same rows.**
- **Every way to load a table fails without its data,** the backfill too: an empty source, a period without rows, or an id
  without its pair in the other table.
- **A known gap is accepted by its name,** and only while it is empty. A condition would also accept the next failure.
- **A load that builds on the period before fails without it,** unless neither the table nor the source has anything
  earlier.

## Conclusions

- **A conclusion says no more than what was measured.** Measure with the settings that the job uses, compare rates only
  between groups that are alike, and call an option the best only of those tried, and say how many.

## Tests

- **Every table has tests** for duplicates and a safe rerun, and for each of its sources: one without rows, and one with a
  null in each column that the code reads, if the column accepts them. `make break` breaks the code that exists: it does not show a check that is
  missing.
- **The test of a rerun first changes the loaded table and adds a row that is not in the source.** Over an untouched
  table, a wrong load passes.
- **A test can tell the right logic from the simple mistake:** at least one case gives a different result with each.
- **Tests of Postgres get their connection from `load_once`,** or from a fixture that uses it, such as `db`. It loads the
  same tables only once and undoes what each test changes, so the course database stays as it was. A test must not
  commit.
- **Tests of Spark use the `spark` fixture,** one session for all, in UTC. They compare tables with `assertDataFrameEqual`,
  which does not depend on the order of the rows. It takes 1.0 and 1.000001 as equal, and also two long ids kept as
  decimals: pass `rtol=0, atol=0` when that matters.
