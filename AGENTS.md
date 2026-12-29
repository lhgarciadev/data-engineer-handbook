# data-engineer-handbook, personal fork

A public fork of [DataExpert-io/data-engineer-handbook](https://github.com/DataExpert-io/data-engineer-handbook), used to
work through the modules of `intermediate-bootcamp/materials`. The first two use PostgreSQL 14 and the third one PySpark,
and the three are done. Each one has a `README.md` in its folder of `solutions/`.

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

**Before using a course file, read *Errors of the course*** in the `README.md` of its module, in `solutions/`: some queries
fail, and others give a wrong result without an error. For a new module, create that page with its steps and the errors
found.

## Commands

**Start Claude at the root of the repo.** Started in a subfolder, such as the one of the module, it does not load
`git-guard`, and destructive git commands are not blocked.

- `make setup`: once per clone. Installs the tools, turns on the git hooks and points `gh` at this fork.
- `claude plugin install mattpocock-skills@claude-plugins-official --scope project`: once per clone, in the terminal.
  It has the review of step 5 of *How work moves here*.
- `make db`: starts the course database, the same for modules 1 and 2, and waits for it. Needs Docker.
- `make check`: every gate. The pre-push hook runs it.
- `make break LIST=file`: breaks the code on purpose, in copies, to see if the tests notice.
- `make format`: formats the SQL and the Python.

**`make restart` and `make down` in the course folder delete the database,** with every table created by hand. What must
survive goes in a `.sql` file.

## How work moves here

1. **One step of the module, one branch, one PR.** The course is the spec, so there is no `/to-spec` or `/to-tickets`.
2. **Read `CODING_STANDARDS.md` before writing a table, a load, a test or a conclusion,** in each step. The review
   checks the change against it. The rule broken most: **a null never becomes a real value,** neither in an `ELSE` nor
   in a `COALESCE`.
3. **Break the code on purpose before the review,** with `make break LIST=file`. Every mistake must be caught, or the PR
   says why it does not change the result. The format of the list is at the top of `solutions/break_on_purpose.py`.
4. **Run the final query on the real data too,** and say in the PR what was checked and how many rows were wrong.
5. **Done means `make check` passes.** Then run `/mattpocock-skills:code-review main` and say in the PR what it found.
6. **A person merges.**
7. **A wrong decision of the agent is written down when someone notices it,** in the same PR, in its own table of
   `docs/kit-needs.md`. The errors of the course go in the `README.md` of their module.
8. **`docs/kit-needs.md` is read when a module starts and updated when it ends.** Before starting, confirm its forecast and
   propose what to add. When something is missing or fails twice, add a row without being asked. A finding that helps other
   projects is proposed as an anonymous issue for the kit, `lhgarciadev/claude-skills`, created only after a person
   approves it.
