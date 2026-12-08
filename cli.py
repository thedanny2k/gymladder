"""GymLadder terminal menu: the same operations as the web app, as a numbered menu.

Run:  python cli.py

Pick an operation by number and answer the prompts. Every prompt's answer is
passed to db.py, which sends it to SQLite as a ? parameter. Type S at the main
menu to toggle "show SQL", which prints each statement and its bound values.
"""
import sys

import db

SHOW_SQL = False
REMEMBER = {"player": None, "coach": None}   # last player/coach used, offered as the default


# ------------------------------------------------------------------ input helpers
def ask(prompt, default=None, cast=str, required=True, choices=None):
    """Prompt until the answer converts with `cast` (and is one of `choices`, if given)."""
    hint = f" [{default}]" if default not in (None, "") else ""
    while True:
        raw = input(f"  {prompt}{hint}: ").strip()
        if raw == "" and default is not None:
            raw = str(default)
        if raw == "":
            if not required:
                return None
            print("    Please enter a value.")
            continue
        try:
            value = cast(raw)
        except ValueError:
            print(f"    '{raw}' isn't a valid {cast.__name__ if cast is not str else 'value'}.")
            continue
        if choices and value not in choices:
            print(f"    Choose one of: {', '.join(map(str, choices))}")
            continue
        return value


def yes(prompt):
    return ask(prompt + " (y/n)", "n").lower().startswith("y")


def table(rows, cols, headers=None):
    """Print rows as an aligned text table. `cols` are column names or (header, function) pairs."""
    if not rows:
        print("  (no rows)")
        return
    specs = [(c, (lambda r, c=c: r[c])) if isinstance(c, str) else c for c in cols]
    data = [[("" if f(r) is None else str(f(r))) for _, f in specs] for r in rows]
    heads = headers or [h for h, _ in specs]
    widths = [max(len(str(h)), *(len(d[i]) for d in data)) for i, h in enumerate(heads)]
    print("  " + "  ".join(str(h).ljust(widths[i]) for i, h in enumerate(heads)))
    print("  " + "  ".join("-" * w for w in widths))
    for d in data:
        print("  " + "  ".join(d[i].ljust(widths[i]) for i in range(len(d))))


def rank(tier, division):
    return db.rank_label(tier, division)


def pick_player(con):
    rows = db.list_players(con)
    table(rows, ["player_id", "username", ("rank", lambda r: rank(r["best_tier"], r["best_division"])),
                 "profile_level", "coach_name"])
    pid = ask("Player id", REMEMBER["player"], int, choices=[r["player_id"] for r in rows])
    REMEMBER["player"] = pid
    return pid


def pick_coach(con):
    rows = db.list_coaches(con)
    table(rows, ["coach_id", ("name", lambda r: f"{r['first_name']} {r['last_name']}"), "specialty", "roster_size"])
    cid = ask("Coach id", REMEMBER["coach"], int, choices=[r["coach_id"] for r in rows])
    REMEMBER["coach"] = cid
    return cid


def pick_exercise(con, prompt="Exercise id", required=True):
    rows = db.list_exercises(con)
    print("  " + ", ".join(f"{r['exercise_id']}={r['exercise_name']}" for r in rows))
    return ask(prompt, None, int, required=required, choices=[r["exercise_id"] for r in rows])


def date_or_none(prompt):
    while True:
        value = ask(prompt + " (YYYY-MM-DD, blank for none)", required=False)
        if value is None or (len(value) == 10 and value[4] == "-" and value[7] == "-"):
            return value
        print("    Use the format YYYY-MM-DD.")


# ------------------------------------------------------------------ player operations
def op_create_player(con):
    username = ask("Username")
    email = ask("Email")
    bw = ask("Body weight (lb)", cast=float)
    pid = db.create_player(con, username, email, bw)
    REMEMBER["player"] = pid
    print(f"  Created player {pid}. Every lift starts at Iron 1.")


def op_profile(con):
    pid = pick_player(con)
    p = db.get_player(con, pid)
    print(f"\n  {p['username']} · level {p['profile_level']} · {p['total_xp']:,} XP · {p['coach_name']} · {p['activity_status']}")
    print("\n  Rank on each lift")
    table(db.lift_progress(con, pid), [
        "exercise_name", ("rank", lambda r: rank(r["tier_name"], r["division"])),
        ("next rank", lambda r: rank(r["next_tier"], r["next_division"]) if r["next_tier"] else "top"),
        ("needs", lambda r: (f"{r['next_sets']}x{r['next_reps']}" + (f" @ {r['next_weight']} lb" if r["next_weight"] else " reps"))
         if r["next_tier"] else ""),
        ("best", lambda r: (f"{r['best_reps']} reps" if r["is_bodyweight"] else f"{r['best_weight']:g} lb")
         if r["best_weight"] is not None else "-")])
    print("\n  Closest to a rank-up")
    table(db.closest_rank_ups(con, pid)[:3], [
        "exercise_name", ("next", lambda r: rank(r["next_tier"], r["next_division"])),
        ("to go", lambda r: f"{r['gap']:g} {r['unit']}"), ("progress", lambda r: f"{r['pct']:.0f}%")])
    print("\n  Coach goals")
    table(db.player_goals(con, pid), ["goal_id", "exercise_name", "target_weight_lbs", "target_reps", "target_sets",
                                      "due_date", "status"])


def op_log_workout(con):
    pid = pick_player(con)
    sets = []
    print("  Enter one exercise at a time. Leave the exercise blank when you're done.")
    while True:
        ex = pick_exercise(con, "Exercise id (blank to finish)", required=False)
        if ex is None:
            break
        n = ask("How many sets", 3, int)
        reps = ask("Reps per set", 5, int)
        weight = ask("Weight (lb, 0 for bodyweight)", 0, float)
        sets += [(ex, reps, weight)] * n
    if not sets:
        print("  Nothing logged.")
        return
    minutes = ask("Duration (minutes)", required=False, cast=int)
    notes = ask("Notes", required=False)
    r = db.log_workout(con, pid, sets, duration_minutes=minutes, notes=notes)
    print(f"\n  Saved session {r['session_id']}: {r['set_count']} sets, {r['volume']:,.0f} lb volume, "
          f"+{r['xp_after'] - r['xp_before']} XP (level {r['level_before']} -> {r['level_after']})")
    for pr in r["promotions"]:
        print(f"  RANK UP  {pr['exercise']}: {pr['old']} -> {pr['new']}  (+{pr['xp']} XP)")
    for q in r["quests"]:
        print(f"  QUEST    {q['title']} complete (+{q['xp']} XP)")
    for g in r["goals"]:
        print(f"  GOAL     {g['exercise_name']} {g['target_sets']}x{g['target_reps']} @ {g['target_weight_lbs']:g} lb achieved")


def op_history(con):
    pid = pick_player(con)
    ex = pick_exercise(con, "Only sessions with exercise id (blank for all)", required=False)
    date_from, date_to = date_or_none("From date"), date_or_none("To date")
    rows = db.session_history(con, pid, ex, date_from, date_to, limit=20)
    t = db.history_totals(con, pid, ex, date_from, date_to)
    table(rows, ["session_id", ("started", lambda r: r["started_at"][:16]), "duration_minutes", "set_count",
                 ("volume", lambda r: f"{r['total_volume']:,.0f}"), "xp_earned", "coach_rating"])
    print(f"  Totals: {t['sessions']} sessions, {t['sets']} sets, {t['volume']:,.0f} lb, {t['xp']:,} XP"
          + (" (showing the latest 20)" if t["sessions"] > 20 else ""))
    if rows and yes("Show the sets of one session?"):
        sid = ask("Session id", rows[0]["session_id"], int)
        table(db.session_sets(con, sid), ["set_number", "exercise_name", "reps_completed", "weight_lbs", "xp_earned"])


def op_records(con):
    pid = pick_player(con)
    table(db.personal_records(con, pid), ["exercise_name", "weight_lbs", "reps_completed",
                                          ("date", lambda r: r["started_at"][:10])])


def op_quests(con):
    pid = pick_player(con)
    print("\n  Your quests")
    mine = db.my_quests(con, pid)
    table(mine, ["quest_id", "title", "quest_type", ("progress", lambda r: f"{r['progress']:,.0f}/{r['target_value']:,.0f}"),
                 ("%", lambda r: r["pct"]), "end_date", ("done", lambda r: (r["completed_at"] or "")[:10])])
    print("\n  Available")
    avail = db.available_quests(con, pid)
    table(avail, ["quest_id", "title", "quest_type", "target_value", "xp_reward", "start_date", "end_date"])
    action = ask("A = accept, D = abandon, Enter = back", "", str, required=False)
    if action and action.upper() == "A":
        q = db.accept_quest(con, pid, ask("Quest id to accept", cast=int))
        print(f"  Accepted \"{q['title']}\". Progress counts from now.")
    elif action and action.upper() == "D":
        db.abandon_quest(con, pid, ask("Quest id to abandon", cast=int))
        print("  Quest abandoned.")


def op_leaderboards(con):
    ex = pick_exercise(con)
    table(db.lift_board(con, ex), ["place", "username", ("rank", lambda r: rank(r["tier_name"], r["division"])),
                                   ("since", lambda r: r["ranked_since"][:10])])
    print("\n  Profile XP")
    table(db.xp_board(con)[:10], ["place", "username", "profile_level", "total_xp"])
    days = ask("Volume leaderboard: last how many days", 7, int)
    table(db.volume_board(con, days), ["username", "sessions", ("volume", lambda r: f"{r['volume']:,.0f}")])


def op_body_weight(con):
    pid = pick_player(con)
    bw = ask("New body weight (lb)", db.get_player(con, pid)["body_weight_lbs"], float)
    db.update_body_weight(con, pid, bw)
    print("  Updated. Rank requirements now scale to the new weight.")


def op_delete_session(con):
    pid = pick_player(con)
    table(db.session_history(con, pid, limit=10), ["session_id", "started_at", "set_count", "xp_earned"])
    sid = ask("Session id to delete", cast=int)
    if yes(f"Delete session {sid}?"):
        print(f"  Deleted. {db.delete_session(con, pid, sid)} XP removed; ranks stay.")


def op_delete_player(con):
    pid = pick_player(con)
    name = db.get_player(con, pid)["username"]
    if ask(f"Type {name} to confirm deleting the account and all workouts", required=False) == name:
        db.delete_player(con, pid)
        REMEMBER["player"] = None
        print("  Account deleted.")
    else:
        print("  Cancelled.")


# ------------------------------------------------------------------ coach operations
def op_roster(con):
    cid = pick_coach(con)
    table(db.coach_roster(con, cid), [
        "player_id", "username", ("best rank", lambda r: rank(r["best_tier"], r["best_division"])), "profile_level",
        "sessions_logged", ("last", lambda r: (r["last_session"] or "-")[:10]), "activity_status", "to_review",
        "active_goals", "avg_rating"])
    print("\n  Players without a coach")
    table(db.unassigned_players(con), ["player_id", "username", "profile_level", "activity_status"])
    action = ask("C = claim a player, R = release a player, Enter = back", "", str, required=False)
    if action and action.upper() == "C":
        db.claim_player(con, cid, ask("Player id to claim", cast=int))
        print("  Added to your roster.")
    elif action and action.upper() == "R":
        db.release_player(con, cid, ask("Player id to release", cast=int))
        print("  Released. Your active goals for them were cancelled.")


def op_feedback(con):
    cid = pick_coach(con)
    rows = db.sessions_to_review(con, cid, 15)
    table(rows, ["session_id", "username", ("started", lambda r: r["started_at"][:16]), "set_count",
                 ("volume", lambda r: f"{r['total_volume']:,.0f}")])
    sid = ask("Session id to review", rows[0]["session_id"] if rows else None, int)
    table(db.session_sets(con, sid), ["set_number", "exercise_name", "reps_completed", "weight_lbs"])
    comment = ask("Comment")
    rating = ask("Rating 1-5", 4, int, choices=[1, 2, 3, 4, 5])
    db.give_feedback(con, cid, sid, comment, rating)
    print("  Feedback saved.")


def op_goals(con):
    cid = pick_coach(con)
    table(db.coach_roster(con, cid), ["player_id", "username", "active_goals"])
    pid = ask("Player id", REMEMBER["player"], int)
    db.coached_player(con, cid, pid)
    table(db.player_goals(con, pid), ["goal_id", "exercise_name", "target_weight_lbs", "target_reps", "target_sets",
                                      "due_date", "status", "coach_name"])
    action = ask("N = send a new goal, X = cancel an active goal, Enter = back", "", str, required=False)
    if action and action.upper() == "N":
        ex = pick_exercise(con)
        weight = ask("Target weight (lb, 0 for bodyweight)", 0, float)
        sets = ask("Sets", 3, int)
        reps = ask("Reps", 5, int)
        due = ask("Due date (YYYY-MM-DD)")
        msg = ask("Message", required=False)
        gid = db.send_goal(con, cid, pid, ex, weight, reps, sets, due, msg)
        print(f"  Goal {gid} sent.")
    elif action and action.upper() == "X":
        db.cancel_goal(con, cid, ask("Goal id to cancel", cast=int))
        print("  Goal cancelled.")


def op_quest_admin(con):
    table(db.quest_overview(con), ["quest_id", "title", "quest_type", "target_value", "xp_reward", "start_date",
                                   "end_date", "state", "accepted", "completed"])
    action = ask("N = create a quest, X = delete a quest nobody accepted, Enter = back", "", str, required=False)
    if action and action.upper() == "N":
        title = ask("Title")
        print("  Types: " + ", ".join(db.QUEST_TYPES))
        qtype = ask("Type", "SESSION_COUNT", lambda s: s.upper(), choices=list(db.QUEST_TYPES))
        target = ask("Target value", cast=float)
        reward = ask("XP reward", 300, int)
        start = ask("Start date (YYYY-MM-DD)", db.today())
        end = ask("End date (YYYY-MM-DD)")
        print(f"  Created quest {db.create_quest(con, title, qtype, target, reward, start, end)}.")
    elif action and action.upper() == "X":
        db.delete_quest(con, ask("Quest id to delete", cast=int))
        print("  Quest deleted.")


def op_analytics(con):
    cid = pick_coach(con)
    weeks = ask("Weekly volume: how many weeks back", 4, int)
    table(db.weekly_volume(con, cid, weeks), ["username", "week_of", "sessions",
                                              ("volume", lambda r: f"{r['volume']:,.0f}"),
                                              ("change", lambda r: "" if r["change"] is None else f"{r['change']:+,.0f}")])
    days = ask("Inactive players: no workout in how many days", 14, int)
    table(db.inactive_players(con, cid, days), ["username", "last_session", "days_since", "sessions_logged"])
    print("\n  Rank distribution (players per tier)")
    table(db.rank_distribution(con, cid), ["exercise_name", "iron", "bronze", "silver", "gold", "platinum", "diamond_plus"])


def op_ladders(con):
    ex = pick_exercise(con)
    table(db.ladder(con, ex), [("rank", lambda r: rank(r["tier_name"], r["division"])), "weight_bw_ratio",
                               "required_reps", "required_sets", "promotion_xp", "players_here"])


def op_add_exercise(con):
    name = ask("Exercise name")
    mtype = ask("Movement type", "COMPOUND", lambda s: s.upper(), choices=["COMPOUND", "ISOLATION"])
    mult = ask("XP multiplier", 1.5, float)
    bw = yes("Bodyweight lift (ladder by reps)?")
    lo = hi = 0
    if not bw:
        lo = ask("Body-weight ratio for Iron 2", 0.4, float)
        hi = ask("Body-weight ratio for Mythic", 2.0, float)
    ex = db.add_exercise(con, name, mtype, mult, bw, lo, hi)
    print(f"  Added exercise {ex} with an 18-step ladder. Every player starts it at Iron 1.")


# ------------------------------------------------------------------ menu
MENU = [
    ("PLAYER", None),
    ("1", ("Create a player account", op_create_player)),
    ("2", ("View player profile, ranks and goals", op_profile)),
    ("3", ("Log a workout", op_log_workout)),
    ("4", ("Workout history (filter by lift and dates)", op_history)),
    ("5", ("Personal records", op_records)),
    ("6", ("Quests: view, accept, abandon", op_quests)),
    ("7", ("Leaderboards", op_leaderboards)),
    ("8", ("Update body weight", op_body_weight)),
    ("9", ("Delete a workout", op_delete_session)),
    ("10", ("Delete a player account", op_delete_player)),
    ("COACH", None),
    ("11", ("Roster: view, claim, release players", op_roster)),
    ("12", ("Review a session and leave feedback", op_feedback)),
    ("13", ("Goals: send or cancel", op_goals)),
    ("14", ("Quests: create or delete", op_quest_admin)),
    ("15", ("Roster analytics", op_analytics)),
    ("16", ("View a rank ladder", op_ladders)),
    ("17", ("Add an exercise with its ladder", op_add_exercise)),
]


def main():
    global SHOW_SQL
    con = db.connect()
    db.expire_goals(con)
    ops = {k: v for k, v in MENU if v}
    while True:
        print("\n========== GymLadder ==========")
        for key, item in MENU:
            print(f"\n {key}" if item is None else f"  {key:>2}. {item[0]}")
        print(f"\n   S. Show SQL: {'ON' if SHOW_SQL else 'off'}     0. Quit")
        choice = input("\nChoose an option: ").strip().upper()
        if choice == "0":
            break
        if choice == "S":
            SHOW_SQL = not SHOW_SQL
            continue
        if choice not in ops:
            print("  Not an option. Enter a number from the menu.")
            continue
        title, func = ops[choice]
        print(f"\n--- {title} ---")
        con.log.clear()
        try:
            func(con)
        except db.AppError as e:
            print(f"  ! {e}")
        except (KeyboardInterrupt, EOFError):
            print("\n  Cancelled.")
        if SHOW_SQL:
            print("\n  SQL sent to SQLite:")
            for sql, params in con.log:
                print("    " + sql.replace("\n", "\n    "))
                print(f"    ? values -> {params}\n")
        input("\nPress Enter to return to the menu...")
    con.close()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit(0)
