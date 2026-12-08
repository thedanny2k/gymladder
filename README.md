# GymLadder: Fun Interactive Fitness Logging App

CSE 111, Fall 2026, Checkpoint 3. Team: Yuman Li, Danny Yang.

GymLadder turns a workout log into a game. Every lift has its own rank
ladder from **Iron 1 to Mythic**, scaled to the lifter's body weight. Every
set earns XP for the player's profile level. Coaches review workouts, send
goals and run time-boxed quests. All database work is behind an interactive
menu, available as a web app and as a terminal menu.

## Quick start

Requires Python 3.9 or newer.

```bash
pip install -r requirements.txt
python app.py          # web app: open http://127.0.0.1:5000
python cli.py          # the same operations as a numbered terminal menu
```

The populated database `Checkpoint3-dbase.sqlite3` is included. To reset it
to the original sample data (for example, before a demo), run:

```bash
python build_db.py
```

To run the 15 integration tests on a throwaway copy of the database:

```bash
python -m unittest discover tests -v
```

**VS Code:** open the `GymLadder` folder, choose a Python interpreter
(Ctrl/Cmd+Shift+P, then "Python: Select Interpreter"), open a terminal
(Ctrl+`) and run the commands above.

## Files

| File | What it does |
|---|---|
| `app.py` | Flask web app. Each route reads the form or URL, calls one `db.py` function and renders a template. |
| `cli.py` | Numbered terminal menu with the same 17 operations. Type `S` to print the SQL of each operation. |
| `db.py` | **The data layer.** Every SQL statement the app runs, with user input bound to `?` placeholders. |
| `build_db.py` | Builds `Checkpoint3-dbase.sqlite3` from `sql/` and logs the sample workouts through `db.py`. |
| `sql/schema.sql` | The 11 tables (unchanged since Checkpoint 1). |
| `sql/indexes.sql` | The 5 indexes (Checkpoint 2). |
| `sql/views_triggers.sql` | The 5 views and 5 triggers that enforce the game rules. |
| `Checkpoint3-script.sql` | Checkpoint 3 SQL: the views, the triggers and the app's statements with sample values. |
| `Checkpoint3-dbase.sqlite3` | The populated database. |
| `templates/`, `static/` | Jinja HTML templates and the stylesheet for the web app. |
| `tests/test_app.py` | Integration tests for the data layer and every web page. |

## How the database does the work

The rules live in SQLite triggers, so they hold no matter which front end
writes the data:

* `trg_SetLogs_AwardXPAndRankUp`: each new set gets its XP
  (reps × load × multiplier / 20). If the session now meets a higher rank's
  requirement (sets × reps at a multiple of body weight), the lift is promoted
  and the rank's promotion XP is added.
* `trg_SetLogs_CheckGoals`: marks a coach goal `ACHIEVED` once a session meets it.
* `trg_Players_StartAtIron` and `trg_Exercises_StartAtIron`: new players and new
  lifts start at Iron 1.
* `trg_PlayerLiftRanks_NoDemotion`: ranks never drop (`RAISE(ABORT)`).

The views (`View_PlayerProfile`, `View_LiftProgress`, `View_LiftRankBoard`,
`View_SessionSummary`, `View_QuestProgress`) give both front ends the same
summaries.

## How user input is kept safe

1. **Parameters, never string building.** Every value from a form or prompt
   reaches SQLite as a `?` parameter:
   ```python
   con.execute("INSERT INTO SetLogs (session_id, set_number, exercise_id, reps_completed, weight_lbs) "
               "VALUES (?, ?, ?, ?, ?)", (session_id, number, exercise_id, reps, weight))
   ```
   Optional filters keep the SQL text fixed by passing `NULL`:
   `AND (? IS NULL OR V.started_at >= ?)`.
2. **Validation in layers.** The web forms and terminal prompts check types.
   `db.py` checks ranges and ownership (a coach can only change their own
   players' data) and raises `AppError` with a readable message. The tables'
   `CHECK`, `UNIQUE` and `FOREIGN KEY` constraints back this up
   (`PRAGMA foreign_keys = ON` on every connection).
3. **Transactions.** Each change runs inside `with con:`. It commits if every
   statement succeeds and rolls back otherwise, so a bad set never leaves half
   a workout behind.
4. **"Show SQL".** Every web page has a drawer that lists the statements it ran
   and the values bound to each `?` (`db.TracedConnection`). In the terminal
   menu, type `S` for the same.

## Menu of operations

| # | Operation | Kind | SQL |
|---|---|---|---|
| 1 | Create a player account | INSERT | trigger adds Iron 1 rows |
| 2 | View player profile, ranks and goals | Retrieval | views, CTE + ROW_NUMBER |
| 3 | Log a workout | INSERT | fires the XP/rank and goal triggers; quest UPDATE |
| 4 | Workout history (filter by lift and dates) | Retrieval | view, EXISTS, aggregates |
| 5 | Personal records | Retrieval | ROW_NUMBER window |
| 6 | Quests: view, accept, abandon | Retrieval, INSERT, DELETE | NOT EXISTS, CASE progress |
| 7 | Leaderboards | Retrieval | DENSE_RANK, GROUP BY + HAVING |
| 8 | Update body weight | UPDATE | |
| 9 | Delete a workout | UPDATE + DELETE | cascade to sets |
| 10 | Delete a player account | DELETE | ON DELETE CASCADE |
| 11 | Roster: view, claim, release players | Retrieval, UPDATE | per-player aggregates |
| 12 | Review a session and leave feedback | UPDATE | rating CHECK 1–5 |
| 13 | Goals: send or cancel | INSERT, DELETE | ownership in WHERE |
| 14 | Quests: create or delete | INSERT, DELETE | CHECK dates, NOT EXISTS guard |
| 15 | Roster analytics | Retrieval | LAG, NOT EXISTS, CASE pivot |
| 16 | View a rank ladder | Retrieval | join |
| 17 | Add an exercise with its ladder | INSERT, INSERT … SELECT | trigger adds Iron 1 rows |

In the web app, choose a player or coach on the home page; the navigation bar
then lists that role's operations.

## Demo scenario (5 minutes): a new member's first day

Run `python build_db.py` first so the data matches.

1. **Home page, New player:** try username `ironmike`. The page says the
   username is taken (UNIQUE constraint). Change it to `jordan_lifts`,
   jordan@example.com, 170 lb. The profile shows Iron 1 on all 8 lifts,
   created by a trigger.
2. **Log workout:** Barbell Bench Press 3 × 5 @ 135, Back Squat 3 × 5 @ 185,
   Barbell Row 3 × 5 @ 115. Result: Bench and Squat Iron 1 → Bronze 3, Row
   Iron 1 → Bronze 2, 1,354 XP, level 1 → 2.
3. Open **Show SQL** at the bottom of the page to see the `?` placeholders and values.
4. **Leaderboard:** jordan is 5th on bench and 12th on XP.
5. **Coach Marcus → Roster:** add jordan_lifts to the roster, open jordan,
   send a goal (bench 3 × 5 @ 155, due 2026-12-20).
6. **jordan_lifts → Profile → Account:** delete the account. ON DELETE
   CASCADE removes the workout, sets, ranks and goal.

## Sample data

12 players, 3 coaches, 8 exercises with 18-step ladders (144 rows), 19 ranks,
218 workouts and 2,229 sets from 2026-09-21 to 2026-12-05, 10 quests with 41
acceptances, and 12 coach goals. `build_db.py` uses a fixed random seed, so it
builds the same database every time.
