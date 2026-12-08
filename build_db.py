"""Build Checkpoint3-dbase.sqlite3: the 11-table GymLadder schema, its indexes,
views and triggers, and reproducible sample data from September to early December 2026.

Every workout is logged through db.log_workout, the same function the app uses,
so the triggers award every set's XP, every rank-up and every coach goal.

Run:  python build_db.py        (deterministic: same database every run)
"""
import os
import random
from datetime import date, timedelta

import db

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "Checkpoint3-dbase.sqlite3")
SNAPSHOT_DAY = "2026-12-07"   # goals due before this day that were never met are EXPIRED

TIERS = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "DIAMOND"]

# name, type, xp multiplier, bodyweight?, ladder ratio at Iron 2, ratio at Mythic
EXERCISES = [
    ("Barbell Bench Press", "COMPOUND", 1.50, 0, 0.40, 2.00),
    ("Back Squat", "COMPOUND", 1.75, 0, 0.50, 2.75),
    ("Deadlift", "COMPOUND", 2.00, 0, 0.60, 3.25),
    ("Overhead Press", "COMPOUND", 1.50, 0, 0.25, 1.30),
    ("Barbell Row", "COMPOUND", 1.25, 0, 0.35, 1.75),
    ("Pull-Up", "COMPOUND", 1.50, 1, None, None),
    ("Barbell Curl", "ISOLATION", 1.00, 0, 0.15, 0.85),
    ("Dip", "COMPOUND", 1.25, 1, None, None),
]
BENCH, SQUAT, DEADLIFT, OHP, ROW, PULLUP, CURL, DIP = range(1, 9)

COACHES = [
    (1, "Ana", "Ruiz", "ana.ruiz@gymladder.app", "NSCA-CSCS", "Powerlifting"),
    (2, "Marcus", "Lee", "marcus.lee@gymladder.app", "NASM-CPT", "Hypertrophy"),
    (3, "Priya", "Shah", "priya.shah@gymladder.app", "ACE-CPT", "Strength and Conditioning"),
]

# id, username, email, join date, body weight, coach, accessory lifts
PLAYERS = [
    (1, "ironmike", "mike@example.com", "2026-09-14", 180.0, 1, [CURL]),
    (2, "liftlena", "lena@example.com", "2026-09-15", 135.0, 1, []),
    (3, "deadlift_dan", "dan@example.com", "2026-09-14", 210.0, 2, [DIP]),
    (4, "squatsam", "sam@example.com", "2026-09-20", 160.0, None, []),
    (5, "benchbecca", "becca@example.com", "2026-09-18", 150.0, 2, [CURL]),
    (6, "rowrafa", "rafa@example.com", "2026-09-21", 175.0, 1, []),
    (7, "curlcarla", "carla@example.com", "2026-09-22", 128.0, 3, [CURL]),
    (8, "pullup_pete", "pete@example.com", "2026-09-16", 165.0, 2, [DIP]),
    (9, "newbie_noah", "noah@example.com", "2026-10-05", 190.0, None, []),
    (10, "quietkai", "kai@example.com", "2026-11-02", 155.0, 3, []),
    (11, "steady_sofia", "sofia@example.com", "2026-10-10", 142.0, 3, [CURL]),
    (12, "bulk_brandon", "brandon@example.com", "2026-11-01", 205.0, None, [DIP]),
]

# starting load (lb; reps for Pull-Up and Dip) for each lift
START = {
    1: {BENCH: 165, SQUAT: 205, DEADLIFT: 255, OHP: 95, ROW: 135, PULLUP: 6, CURL: 60, DIP: 8},
    2: {BENCH: 75, SQUAT: 105, DEADLIFT: 135, OHP: 50, ROW: 70, PULLUP: 2, CURL: 30, DIP: 3},
    3: {BENCH: 185, SQUAT: 275, DEADLIFT: 365, OHP: 115, ROW: 165, PULLUP: 5, CURL: 70, DIP: 10},
    4: {BENCH: 115, SQUAT: 185, DEADLIFT: 225, OHP: 75, ROW: 115, PULLUP: 3, CURL: 45, DIP: 5},
    5: {BENCH: 115, SQUAT: 135, DEADLIFT: 185, OHP: 65, ROW: 95, PULLUP: 4, CURL: 40, DIP: 6},
    6: {BENCH: 135, SQUAT: 185, DEADLIFT: 245, OHP: 85, ROW: 135, PULLUP: 6, CURL: 55, DIP: 8},
    7: {BENCH: 65, SQUAT: 95, DEADLIFT: 135, OHP: 45, ROW: 65, PULLUP: 3, CURL: 35, DIP: 4},
    8: {BENCH: 135, SQUAT: 185, DEADLIFT: 225, OHP: 85, ROW: 125, PULLUP: 10, CURL: 50, DIP: 12},
    9: {BENCH: 135, SQUAT: 185, DEADLIFT: 225, OHP: 85, ROW: 115, PULLUP: 2, CURL: 50, DIP: 3},
    11: {BENCH: 85, SQUAT: 115, DEADLIFT: 155, OHP: 55, ROW: 80, PULLUP: 2, CURL: 35, DIP: 3},
    12: {BENCH: 185, SQUAT: 225, DEADLIFT: 275, OHP: 105, ROW: 155, PULLUP: 4, CURL: 65, DIP: 8},
}
STEP = {BENCH: 5, SQUAT: 10, DEADLIFT: 10, OHP: 2.5, ROW: 5, PULLUP: 1, CURL: 2.5, DIP: 1}
LIGHT_STEP = {BENCH: 2.5, SQUAT: 5, DEADLIFT: 5, OHP: 2.5, ROW: 2.5, PULLUP: 1, CURL: 2.5, DIP: 1}
LIGHT_PLAYERS = {2, 5, 7, 11}      # smaller jumps
BREAK = {"2026-11-26", "2026-11-27"}   # Thanksgiving


def days(start, end, weekdays):
    """Dates from start to end (inclusive) on the given weekdays (Mon=0), skipping the break."""
    d, out = date.fromisoformat(start), []
    while d <= date.fromisoformat(end):
        if d.weekday() in weekdays and d.isoformat() not in BREAK:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


SCHEDULE = {
    1: days("2026-09-21", "2026-12-04", {0, 2, 4}),
    2: days("2026-09-22", "2026-12-03", {1, 3}),
    3: days("2026-09-21", "2026-12-04", {0, 2, 4}),
    4: days("2026-09-27", "2026-11-08", {6}),
    5: days("2026-09-21", "2026-12-03", {0, 3}),
    6: days("2026-09-22", "2026-10-31", {1, 5}),
    7: days("2026-09-23", "2026-12-05", {2, 5}),
    8: days("2026-09-21", "2026-12-04", {0, 2, 4}),
    9: ["2026-10-06", "2026-10-09"],
    10: [],
    11: days("2026-10-12", "2026-12-04", {0, 2, 4}),
    12: days("2026-11-03", "2026-12-05", {1, 3, 5}),
}

QUESTS = [
    (1, "October Volume Grind", "TOTAL_VOLUME", 50000, 500, "2026-10-01", "2026-10-31"),
    (2, "Rep Machine", "TOTAL_REPS", 400, 400, "2026-10-01", "2026-10-31"),
    (3, "Climb the Ladder", "RANK_UPS", 3, 750, "2026-10-01", "2026-11-30"),
    (4, "Three-a-Week", "SESSION_COUNT", 3, 300, "2026-10-19", "2026-10-25"),
    (5, "November Kickoff", "SESSION_COUNT", 10, 600, "2026-11-01", "2026-11-30"),
    (6, "Turkey Burner", "TOTAL_VOLUME", 30000, 450, "2026-11-20", "2026-11-30"),
    (7, "December Rep Rally", "TOTAL_REPS", 500, 500, "2026-12-01", "2026-12-31"),
    (8, "Halloween Heavy", "SESSION_COUNT", 4, 350, "2026-10-25", "2026-10-31"),
    (9, "Finals Week Grind", "SESSION_COUNT", 3, 400, "2026-12-07", "2026-12-13"),
    (10, "Winter Break Volume", "TOTAL_VOLUME", 60000, 600, "2026-12-14", "2027-01-03"),
]

ACCEPTED = [  # player, quest, accepted_at
    (1, 1, "2026-10-01 07:00:00"), (1, 2, "2026-10-01 07:00:00"), (1, 3, "2026-10-01 07:00:00"),
    (1, 5, "2026-11-01 08:00:00"), (1, 6, "2026-11-20 07:00:00"), (1, 7, "2026-12-01 07:00:00"),
    (2, 2, "2026-10-02 07:30:00"), (2, 3, "2026-10-02 07:30:00"), (2, 4, "2026-10-19 06:45:00"),
    (2, 6, "2026-11-20 18:00:00"), (2, 7, "2026-12-01 18:00:00"),
    (3, 1, "2026-10-01 06:00:00"), (3, 3, "2026-10-01 06:00:00"), (3, 8, "2026-10-25 09:00:00"),
    (3, 5, "2026-11-02 06:00:00"), (3, 6, "2026-11-20 06:00:00"), (3, 7, "2026-12-01 06:00:00"),
    (4, 3, "2026-10-04 10:00:00"),
    (5, 1, "2026-10-03 12:00:00"), (5, 4, "2026-10-19 07:00:00"), (5, 5, "2026-11-01 09:30:00"),
    (5, 7, "2026-12-01 09:00:00"),
    (6, 1, "2026-10-01 08:15:00"), (6, 8, "2026-10-25 08:15:00"),
    (7, 2, "2026-10-05 11:00:00"), (7, 3, "2026-10-05 11:00:00"), (7, 5, "2026-11-01 10:00:00"),
    (7, 7, "2026-12-02 10:00:00"),
    (8, 2, "2026-10-01 06:30:00"), (8, 4, "2026-10-19 06:30:00"), (8, 5, "2026-11-01 06:30:00"),
    (8, 6, "2026-11-21 06:30:00"), (8, 7, "2026-12-01 06:30:00"),
    (9, 2, "2026-10-06 16:00:00"),
    (10, 5, "2026-11-03 19:00:00"),
    (11, 3, "2026-10-12 08:00:00"), (11, 5, "2026-11-01 08:00:00"), (11, 7, "2026-12-01 08:00:00"),
    (12, 3, "2026-11-03 12:00:00"), (12, 6, "2026-11-20 12:00:00"), (12, 7, "2026-12-01 12:00:00"),
]

GOALS = [  # coach, player, exercise, weight, reps, sets, due, message
    (1, 1, SQUAT, 335, 5, 3, "2026-12-15", "Keep adding 10 lb a session and take 335 for 3x5 before winter break."),
    (1, 2, BENCH, 100, 5, 3, "2026-12-18", "Triple-digit bench before winter break."),
    (1, 6, ROW, 185, 5, 3, "2026-10-31", "Strict rows, no hip drive. 185 for 3x5."),
    (2, 3, DEADLIFT, 455, 5, 3, "2026-11-10", "Pull 455 for 3x5 with a reset between reps."),
    (2, 5, BENCH, 140, 5, 3, "2026-11-20", "Pause every rep on the chest."),
    (2, 8, PULLUP, 0, 22, 3, "2026-11-15", "Three sets of 22 strict pull-ups."),
    (3, 7, CURL, 50, 5, 3, "2026-11-30", "Slow negatives on every curl."),
    (3, 10, SQUAT, 135, 5, 3, "2026-12-15", "Start with the empty bar and build to 135."),
    (1, 1, BENCH, 205, 5, 3, "2026-11-06", "Two plates minus a little: 205 for 3x5."),
    (3, 11, OHP, 75, 5, 3, "2026-12-20", "Strict press, no leg drive. 75 for 3x5."),
    (2, 3, DEADLIFT, 525, 5, 3, "2026-12-19", "Stretch goal: 525 for 3x5 before the break."),
    (1, 1, BENCH, 245, 5, 3, "2026-12-20", "Next stop: 245 for 3x5."),
]

FEEDBACK = [  # player, nth most recent session (0 = latest), comment, rating
    (1, 1, "Bench bar speed looked great. Keep elbows tucked on the last rep.", 5),
    (1, 3, "Squat depth was solid. Brace harder before you descend.", 4),
    (2, 1, "Nice steady progress. Add 2.5 lb next bench day.", 4),
    (2, 2, "Good pull-up effort. Use a full dead hang at the bottom.", 4),
    (3, 0, "Deadlift lockout is strong. Don't rush the reset between reps.", 5),
    (3, 3, "Dips were rushed today. Control the descent.", 3),
    (5, 1, "Bench pause looked clean. Keep it up.", 5),
    (5, 3, "Curls swung a bit. Lower the weight and slow down.", 3),
    (6, 0, "Rows are getting sloppy at the top end. Hold here for a week.", 2),
    (7, 0, "Great curl form. You're ready for 5 more pounds.", 5),
    (8, 0, "Pull-up volume is impressive. Add a pause at the top.", 4),
    (8, 4, "Overhead press drifted forward. Squeeze your glutes.", 3),
    (11, 0, "Press is moving well. Keep your ribs down.", 4),
    (11, 2, "Good first month. Rest a full two minutes between squat sets.", 4),
]


def round_to(x, step=2.5):
    return round(x / step) * step


def main():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    open(DB_PATH, "w").close()
    con = db.connect(DB_PATH)
    for name in ("schema.sql", "indexes.sql", "views_triggers.sql"):
        with open(os.path.join(BASE, "sql", name)) as f:
            con.executescript(f.read())
    con.execute("PRAGMA foreign_keys = ON")
    rng = random.Random(111)

    with con:
        # Ranks: rank_id 1 = Iron 1, the default every lift starts at
        order = 0
        for tier in TIERS:
            for division in (1, 2, 3):
                order += 1
                con.execute("INSERT INTO Ranks VALUES (?, ?, ?, ?, ?)",
                            (order, tier, division, order, 0 if order == 1 else 50 * order))
        con.execute("INSERT INTO Ranks VALUES (19, 'MYTHIC', 1, 19, 1500)")
        con.executemany("INSERT INTO Coaches VALUES (?, ?, ?, ?, ?, ?)", COACHES)

    # Exercises and their ladders, through the same function the app's "add exercise" uses
    for name, mtype, mult, bodyweight, lo, hi in EXERCISES:
        db.add_exercise(con, name, mtype, mult, bodyweight, lo, hi)

    with con:
        # trg_Players_StartAtIron gives each player Iron 1 on every lift
        for pid, user, email, joined, bw, coach, _ in PLAYERS:
            con.execute("INSERT INTO Players (player_id, username, email, join_date, body_weight_lbs, coach_id) "
                        "VALUES (?, ?, ?, ?, ?, ?)", (pid, user, email, joined, bw, coach))
        con.executemany("INSERT INTO Quests VALUES (?, ?, ?, ?, ?, ?, ?)", QUESTS)
        con.executemany("INSERT INTO QuestProgress (player_id, quest_id, accepted_at) VALUES (?, ?, ?)", ACCEPTED)
        con.executemany("INSERT INTO Goals (coach_id, player_id, exercise_id, target_weight_lbs, target_reps, "
                        "target_sets, due_date, message) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", GOALS)

    # Workouts in date order across all players, so quest windows and goal checks see the right history
    plan = []
    for pid, _, _, _, _, _, extras in PLAYERS:
        for i, day in enumerate(SCHEDULE[pid]):
            plan.append((day, pid, i, extras))
    plan.sort()

    done = {pid: {ex: 0 for ex in STEP} for pid in START}
    for day, pid, i, extras in plan:
        day_a = i % 2 == 0
        lifts = [BENCH, SQUAT, ROW] if day_a else [OHP, DEADLIFT, PULLUP]
        lifts += [x for x in extras if (x == CURL) == day_a]
        sets = []
        for ex in lifts:
            n = done[pid][ex]
            stall = n // 5            # every 5th exposure the weight repeats
            step = (LIGHT_STEP if pid in LIGHT_PLAYERS else STEP)[ex]
            progress = START[pid][ex] + step * (n - stall)
            if ex in (PULLUP, DIP):
                reps, weight = int(min(20, progress)), 0.0
                sets += [(ex, reps, weight)] * 2
                sets.append((ex, max(1, reps - (1 if rng.random() < 0.25 else 0)), weight))
            else:
                weight = round_to(progress)
                sets += [(ex, 5, weight)] * 2
                sets.append((ex, 4 if rng.random() < 0.12 else 5, weight))
            done[pid][ex] += 1
        hour = rng.choice(["06:15", "07:00", "12:10", "17:30", "18:05", "19:20"])
        notes = rng.choice([None, None, None, "Felt strong today", "Short on sleep", "Gym was packed",
                            "New belt", "Shoulder a little tight", "Great pump"])
        db.log_workout(con, pid, sets, started_at=f"{day} {hour}:00",
                       duration_minutes=45 + 5 * rng.randint(0, 6), notes=notes)

    with con:
        # Coach feedback on recent sessions
        for pid, nth, comment, rating in FEEDBACK:
            sid = con.execute("SELECT session_id FROM WorkoutSessions WHERE player_id = ? "
                              "ORDER BY started_at DESC LIMIT 1 OFFSET ?", (pid, nth)).fetchone()[0]
            con.execute("UPDATE WorkoutSessions SET coach_comment = ?, coach_rating = ? WHERE session_id = ?",
                        (comment, rating, sid))
        # Goals whose due date passed before the snapshot day without being met
        con.execute("UPDATE Goals SET status = 'EXPIRED' WHERE status = 'ACTIVE' AND due_date < ?", (SNAPSHOT_DAY,))
    con.execute("VACUUM")
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in
              ("Coaches", "Players", "Exercises", "Ranks", "RankRequirements", "PlayerLiftRanks", "Quests",
               "QuestProgress", "Goals", "WorkoutSessions", "SetLogs")}
    print("Built", os.path.basename(DB_PATH), counts)
    con.close()


if __name__ == "__main__":
    main()
