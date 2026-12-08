"""GymLadder data layer.

Every database operation the application performs lives in this file, and
every value that comes from the user is passed to SQLite as a parameter
(a ``?`` placeholder), never pasted into the SQL text. Both front ends,
the web app (app.py) and the terminal menu (cli.py), call these functions,
so they behave the same way.

The game rules (XP per set, rank-ups, Iron 1 starting ranks, coach goals,
no demotions) are enforced by triggers in sql/views_triggers.sql. This module
inserts the rows and reads back what the triggers did.

Functions that change data run inside ``with con:``, which commits on success
and rolls the whole operation back if any statement fails.
"""
import os
import sqlite3
import textwrap
from datetime import date, datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("GYMLADDER_DB", os.path.join(BASE, "Checkpoint3-dbase.sqlite3"))

XP_PER_LEVEL = 1000
TS = "%Y-%m-%d %H:%M:%S"
QUEST_TYPES = {
    "TOTAL_VOLUME": "lb lifted",
    "TOTAL_REPS": "reps",
    "SESSION_COUNT": "sessions",
    "RANK_UPS": "lifts ranked up",
}
TIERS = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "DIAMOND", "MYTHIC"]


class AppError(Exception):
    """A problem with the user's input, worded so it can be shown to them."""


# ============================================================ connection
def tidy(sql):
    """Strip the Python indentation from a SQL string so it displays cleanly."""
    lines = sql.strip("\n").splitlines()
    if lines and not lines[0][:1].isspace() and len(lines) > 1:
        return lines[0].strip() + "\n" + textwrap.dedent("\n".join(lines[1:])).rstrip()
    return textwrap.dedent("\n".join(lines)).strip()


class TracedConnection(sqlite3.Connection):
    """A normal SQLite connection that also remembers each statement and the
    values bound to its ? placeholders, so both front ends can show exactly
    what was sent to the database ("Show SQL")."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.log = []

    def execute(self, sql, params=()):
        self.log.append((tidy(sql), tuple(params)))
        return super().execute(sql, params)

    def executemany(self, sql, seq):
        seq = list(seq)
        self.log.append((tidy(sql), (f"{len(seq)} rows",)))
        return super().executemany(sql, seq)


def connect(path=DB_PATH):
    """Open the database with foreign keys enforced and rows readable by column name."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"{path} not found. Run: python build_db.py")
    con = sqlite3.connect(path, factory=TracedConnection)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.log.clear()
    return con


def now():
    return datetime.now().strftime(TS)


def today():
    return date.today().isoformat()


def friendly(exc):
    """Turn a SQLite constraint error into a sentence a user can act on."""
    msg = str(exc)
    if "UNIQUE" in msg and "username" in msg:
        return "That username is taken."
    if "UNIQUE" in msg and "email" in msg:
        return "That email is already registered."
    if "UNIQUE" in msg and "exercise_name" in msg:
        return "An exercise with that name already exists."
    if "UNIQUE" in msg and "QuestProgress" in msg:
        return "You already accepted that quest."
    if "CHECK" in msg:
        return "One of the values is out of range (check numbers and dates)."
    if "FOREIGN KEY" in msg:
        return "That refers to a record that doesn't exist."
    return msg


def check_date(value, label="Date"):
    """Require a real YYYY-MM-DD date, since SQLite stores dates as text."""
    try:
        return date.fromisoformat((value or "").strip()).isoformat()
    except ValueError:
        raise AppError(f"{label} must be a date in the form YYYY-MM-DD.") from None


# ============================================================ display helpers
def level_for(total_xp):
    return total_xp // XP_PER_LEVEL + 1


def rank_label(tier, division):
    if tier is None:
        return "-"
    return "Mythic" if tier == "MYTHIC" else f"{tier.title()} {division}"


# ============================================================ lookups
def list_players(con):
    """All players with their profile summary (View_PlayerProfile), highest XP first."""
    return con.execute(
        "SELECT * FROM View_PlayerProfile ORDER BY total_xp DESC, username").fetchall()


def get_player(con, player_id):
    row = con.execute("SELECT * FROM View_PlayerProfile WHERE player_id = ?", (player_id,)).fetchone()
    if row is None:
        raise AppError(f"No player with id {player_id}.")
    return row


def list_coaches(con):
    """Coaches with roster size (LEFT JOIN + GROUP BY so coaches with no players still appear)."""
    return con.execute(
        """SELECT C.*, COUNT(P.player_id) AS roster_size
           FROM Coaches C LEFT JOIN Players P ON P.coach_id = C.coach_id
           GROUP BY C.coach_id ORDER BY C.last_name""").fetchall()


def get_coach(con, coach_id):
    row = con.execute("SELECT * FROM Coaches WHERE coach_id = ?", (coach_id,)).fetchone()
    if row is None:
        raise AppError(f"No coach with id {coach_id}.")
    return row


def list_exercises(con):
    return con.execute("SELECT * FROM Exercises ORDER BY exercise_id").fetchall()


def get_exercise(con, exercise_id):
    row = con.execute("SELECT * FROM Exercises WHERE exercise_id = ?", (exercise_id,)).fetchone()
    if row is None:
        raise AppError(f"No exercise with id {exercise_id}.")
    return row


# ============================================================ player: account
def create_player(con, username, email, body_weight_lbs, coach_id=None):
    """INSERT a player. trg_Players_StartAtIron gives them Iron 1 on every lift."""
    username, email = (username or "").strip(), (email or "").strip()
    if not username or not email:
        raise AppError("Username and email are required.")
    try:
        with con:
            cur = con.execute(
                "INSERT INTO Players (username, email, join_date, body_weight_lbs, coach_id) "
                "VALUES (?, ?, ?, ?, ?)",
                (username, email, today(), float(body_weight_lbs), coach_id))
    except sqlite3.IntegrityError as e:
        raise AppError(friendly(e)) from e
    return cur.lastrowid


def update_body_weight(con, player_id, body_weight_lbs):
    """UPDATE a player's body weight. Rank requirements scale with it from the next session on."""
    if float(body_weight_lbs) <= 0:
        raise AppError("Body weight must be positive.")
    with con:
        n = con.execute("UPDATE Players SET body_weight_lbs = ? WHERE player_id = ?",
                        (float(body_weight_lbs), player_id)).rowcount
    if n == 0:
        raise AppError(f"No player with id {player_id}.")


def delete_player(con, player_id):
    """DELETE a player. ON DELETE CASCADE removes their sessions, sets, ranks, quests and goals."""
    with con:
        n = con.execute("DELETE FROM Players WHERE player_id = ?", (player_id,)).rowcount
    if n == 0:
        raise AppError(f"No player with id {player_id}.")


# ============================================================ player: ranks
def lift_progress(con, player_id):
    """Rank on every lift plus what the next rank needs (View_LiftProgress)."""
    return con.execute(
        """SELECT * FROM View_LiftProgress WHERE player_id = ?
           ORDER BY rank_order DESC, exercise_name""", (player_id,)).fetchall()


def closest_rank_ups(con, player_id):
    """For each lift, how far the player is from the next rank.

    CTE + window function: in each session, ROW_NUMBER orders the sets that hit
    the next rank's reps by weight (or by reps for bodyweight lifts). The
    N-th best set, where N is the number of sets required, is the heaviest load
    the player has done for the full requirement. The gap is measured from there.
    """
    return con.execute(
        """
        WITH Next AS (
            SELECT exercise_id, exercise_name, is_bodyweight, tier_name, division,
                   next_tier, next_division, next_sets, next_reps, next_weight, next_promotion_xp
            FROM View_LiftProgress
            WHERE player_id = ? AND next_tier IS NOT NULL
        ),
        RankedSets AS (
            SELECT S.exercise_id, S.session_id,
                   CASE WHEN N.is_bodyweight = 1 THEN S.reps_completed ELSE S.weight_lbs END AS amount,
                   ROW_NUMBER() OVER (
                       PARTITION BY S.session_id, S.exercise_id
                       ORDER BY CASE WHEN N.is_bodyweight = 1 THEN S.reps_completed ELSE S.weight_lbs END DESC
                   ) AS nth
            FROM SetLogs S
            JOIN WorkoutSessions W ON W.session_id = S.session_id
            JOIN Next N ON N.exercise_id = S.exercise_id
            WHERE W.player_id = ?
              AND (N.is_bodyweight = 1 OR S.reps_completed >= N.next_reps)
        ),
        Best AS (
            SELECT RS.exercise_id, MAX(RS.amount) AS best_amount
            FROM RankedSets RS JOIN Next N ON N.exercise_id = RS.exercise_id
            WHERE RS.nth = N.next_sets
            GROUP BY RS.exercise_id
        )
        SELECT N.*,
               COALESCE(B.best_amount, 0) AS best_amount,
               MAX(0, CASE WHEN N.is_bodyweight = 1 THEN N.next_reps ELSE N.next_weight END
                      - COALESCE(B.best_amount, 0)) AS gap,
               CASE WHEN N.is_bodyweight = 1 THEN 'reps' ELSE 'lb' END AS unit,
               ROUND(100.0 * COALESCE(B.best_amount, 0)
                     / CASE WHEN N.is_bodyweight = 1 THEN N.next_reps ELSE N.next_weight END, 0) AS pct
        FROM Next N LEFT JOIN Best B ON B.exercise_id = N.exercise_id
        ORDER BY pct DESC, N.exercise_name
        """, (player_id, player_id)).fetchall()


def personal_records(con, player_id):
    """Heaviest set per lift (ROW_NUMBER window), with the date it happened."""
    return con.execute(
        """
        SELECT exercise_name, is_bodyweight, weight_lbs, reps_completed, started_at
        FROM (
            SELECT E.exercise_name, E.is_bodyweight, S.weight_lbs, S.reps_completed, W.started_at,
                   ROW_NUMBER() OVER (PARTITION BY S.exercise_id
                                      ORDER BY S.weight_lbs DESC, S.reps_completed DESC, W.started_at) AS rn
            FROM SetLogs S
            JOIN WorkoutSessions W ON W.session_id = S.session_id
            JOIN Exercises E ON E.exercise_id = S.exercise_id
            WHERE W.player_id = ?
        )
        WHERE rn = 1
        ORDER BY exercise_name
        """, (player_id,)).fetchall()


# ============================================================ player: workouts
def log_workout(con, player_id, sets, started_at=None, duration_minutes=None, notes=None):
    """Log one workout: INSERT the session and its numbered sets in a single transaction.

    ``sets`` is a list of (exercise_id, reps, weight_lbs). Each SetLogs INSERT
    fires trg_SetLogs_AwardXPAndRankUp (XP and rank-ups) and
    trg_SetLogs_CheckGoals (coach goals). Quest completion is then checked with
    complete_quests(). Returns a summary of what changed for the results screen.
    """
    if not sets:
        raise AppError("Add at least one set.")
    clean = []
    for exercise_id, reps, weight in sets:
        reps, weight = int(reps), float(weight or 0)
        if reps <= 0 or weight < 0:
            raise AppError("Reps must be at least 1 and weight can't be negative.")
        clean.append((int(exercise_id), reps, weight))
    if duration_minutes is not None and int(duration_minutes) <= 0:
        raise AppError("Duration must be a positive number of minutes.")
    started_at = started_at or now()

    player = get_player(con, player_id)
    ranks_before = {r["exercise_id"]: r for r in lift_progress(con, player_id)}
    goals_before = {r["goal_id"] for r in con.execute(
        "SELECT goal_id FROM Goals WHERE player_id = ? AND status = 'ACTIVE'", (player_id,))}

    try:
        with con:
            session_id = con.execute(
                "INSERT INTO WorkoutSessions (player_id, started_at, duration_minutes, notes) VALUES (?, ?, ?, ?)",
                (player_id, started_at, duration_minutes, notes)).lastrowid
            for number, (exercise_id, reps, weight) in enumerate(clean, start=1):
                con.execute(
                    "INSERT INTO SetLogs (session_id, set_number, exercise_id, reps_completed, weight_lbs) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (session_id, number, exercise_id, reps, weight))
            quests = complete_quests(con, player_id, started_at)
    except sqlite3.IntegrityError as e:
        raise AppError(friendly(e)) from e

    # Read back what the triggers did
    promotions = []
    for r in lift_progress(con, player_id):
        old = ranks_before.get(r["exercise_id"])
        if old is not None and r["rank_order"] > old["rank_order"]:
            xp = con.execute("SELECT promotion_xp FROM Ranks WHERE rank_id = ?", (r["rank_id"],)).fetchone()[0]
            promotions.append({"exercise": r["exercise_name"],
                               "old": rank_label(old["tier_name"], old["division"]), "old_tier": old["tier_name"],
                               "new": rank_label(r["tier_name"], r["division"]), "new_tier": r["tier_name"],
                               "xp": xp})
    goals = [dict(g) for g in con.execute(
        """SELECT G.goal_id, E.exercise_name, G.target_weight_lbs, G.target_reps, G.target_sets
           FROM Goals G JOIN Exercises E ON E.exercise_id = G.exercise_id
           WHERE G.player_id = ? AND G.status = 'ACHIEVED'""", (player_id,)) if g["goal_id"] in goals_before]
    summary = con.execute("SELECT * FROM View_SessionSummary WHERE session_id = ?", (session_id,)).fetchone()
    xp_after = con.execute("SELECT total_xp FROM Players WHERE player_id = ?", (player_id,)).fetchone()[0]
    return {
        "session_id": session_id,
        "set_count": summary["set_count"],
        "set_xp": summary["xp_earned"],
        "volume": summary["total_volume"],
        "promotions": promotions,
        "quests": quests,
        "goals": goals,
        "xp_before": player["total_xp"],
        "xp_after": xp_after,
        "level_before": level_for(player["total_xp"]),
        "level_after": level_for(xp_after),
    }


def complete_quests(con, player_id, at):
    """Mark accepted quests complete once progress reaches the target, and pay out their XP.

    Runs inside log_workout's transaction. The quest must be open at the
    session's time; progress comes from View_QuestProgress.
    """
    done = con.execute(
        """SELECT quest_id, title, xp_reward, accepted_at FROM View_QuestProgress
           WHERE player_id = ? AND completed_at IS NULL
             AND ? BETWEEN start_date AND end_date || ' 23:59:59'
             AND progress >= target_value""", (player_id, at)).fetchall()
    for q in done:
        con.execute("UPDATE QuestProgress SET completed_at = ? WHERE player_id = ? AND quest_id = ?",
                    (max(at, q["accepted_at"]), player_id, q["quest_id"]))
        con.execute("UPDATE Players SET total_xp = total_xp + ? WHERE player_id = ?",
                    (q["xp_reward"], player_id))
    return [{"title": q["title"], "xp": q["xp_reward"]} for q in done]


def session_history(con, player_id, exercise_id=None, date_from=None, date_to=None, limit=50):
    """A player's workouts (View_SessionSummary), optionally filtered by lift and date range.

    The SQL text never changes: an empty filter is passed as NULL and
    "? IS NULL OR ..." switches that condition off.
    """
    return con.execute(
        """SELECT V.* FROM View_SessionSummary V
           WHERE V.player_id = ?
             AND (? IS NULL OR V.started_at >= ?)
             AND (? IS NULL OR V.started_at < date(?, '+1 day'))
             AND (? IS NULL OR EXISTS (SELECT 1 FROM SetLogs S
                                       WHERE S.session_id = V.session_id AND S.exercise_id = ?))
           ORDER BY V.started_at DESC
           LIMIT ?""",
        (player_id, date_from, date_from, date_to, date_to, exercise_id, exercise_id, limit)).fetchall()


def session_sets(con, session_id):
    return con.execute(
        """SELECT S.*, E.exercise_name, E.is_bodyweight FROM SetLogs S
           JOIN Exercises E ON E.exercise_id = S.exercise_id
           WHERE S.session_id = ? ORDER BY S.set_number""", (session_id,)).fetchall()


def session_cards(con, sessions):
    """Attach each session's sets, grouped by exercise, for display."""
    cards = []
    for s in sessions:
        groups = []
        for st in session_sets(con, s["session_id"]):
            if groups and groups[-1]["exercise"] == st["exercise_name"]:
                groups[-1]["sets"].append(st)
            else:
                groups.append({"exercise": st["exercise_name"], "sets": [st]})
        cards.append({"s": s, "groups": groups})
    return cards


def recent_feedback(con, player_id, limit=3):
    """The player's latest sessions that have coach feedback."""
    return con.execute(
        """SELECT session_id, started_at, coach_comment, coach_rating FROM WorkoutSessions
           WHERE player_id = ? AND coach_comment IS NOT NULL
           ORDER BY started_at DESC LIMIT ?""", (player_id, limit)).fetchall()


def session_player(con, session_id):
    """The player a session belongs to."""
    row = con.execute("SELECT player_id FROM WorkoutSessions WHERE session_id = ?", (session_id,)).fetchone()
    if row is None:
        raise AppError(f"No session with id {session_id}.")
    return row["player_id"]


def history_totals(con, player_id, exercise_id=None, date_from=None, date_to=None):
    """Aggregate totals for the same filters as session_history."""
    return con.execute(
        """SELECT COUNT(*) AS sessions, COALESCE(SUM(set_count), 0) AS sets,
                  COALESCE(SUM(total_volume), 0) AS volume, COALESCE(SUM(xp_earned), 0) AS xp,
                  ROUND(AVG(duration_minutes), 0) AS avg_minutes
           FROM View_SessionSummary V
           WHERE V.player_id = ?
             AND (? IS NULL OR V.started_at >= ?)
             AND (? IS NULL OR V.started_at < date(?, '+1 day'))
             AND (? IS NULL OR EXISTS (SELECT 1 FROM SetLogs S
                                       WHERE S.session_id = V.session_id AND S.exercise_id = ?))""",
        (player_id, date_from, date_from, date_to, date_to, exercise_id, exercise_id)).fetchone()


def delete_session(con, player_id, session_id):
    """DELETE a workout the player logged by mistake (its sets cascade).

    XP and ranks already earned stay: ranks never drop, and the XP is backed out
    with an UPDATE so the profile total stays equal to what remains.
    """
    with con:
        row = con.execute("SELECT xp_earned FROM View_SessionSummary WHERE session_id = ? AND player_id = ?",
                          (session_id, player_id)).fetchone()
        if row is None:
            raise AppError("That workout doesn't belong to this player.")
        con.execute("UPDATE Players SET total_xp = MAX(0, total_xp - ?) WHERE player_id = ?",
                    (row["xp_earned"], player_id))
        con.execute("DELETE FROM WorkoutSessions WHERE session_id = ? AND player_id = ?", (session_id, player_id))
    return row["xp_earned"]


# ============================================================ player: quests
def my_quests(con, player_id):
    """Accepted quests with progress (View_QuestProgress): running ones first, then ended, then completed."""
    return con.execute(
        """SELECT V.*, MIN(100, CAST(ROUND(100.0 * progress / target_value) AS INTEGER)) AS pct
           FROM View_QuestProgress V
           WHERE V.player_id = ?
           ORDER BY V.completed_at IS NOT NULL, V.end_date < ?, V.end_date, V.title""",
        (player_id, today())).fetchall()


def available_quests(con, player_id):
    """Quests still open that the player hasn't accepted (NOT EXISTS)."""
    return con.execute(
        """SELECT Q.*, (SELECT COUNT(*) FROM QuestProgress QP WHERE QP.quest_id = Q.quest_id) AS taken_by
           FROM Quests Q
           WHERE Q.end_date >= ?
             AND NOT EXISTS (SELECT 1 FROM QuestProgress QP
                             WHERE QP.quest_id = Q.quest_id AND QP.player_id = ?)
           ORDER BY Q.start_date, Q.end_date""", (today(), player_id)).fetchall()


def accept_quest(con, player_id, quest_id):
    """INSERT into QuestProgress. Progress counts from now."""
    q = con.execute("SELECT * FROM Quests WHERE quest_id = ? AND end_date >= ?", (quest_id, today())).fetchone()
    if q is None:
        raise AppError("That quest doesn't exist or has already ended.")
    try:
        with con:
            con.execute("INSERT INTO QuestProgress (player_id, quest_id, accepted_at) VALUES (?, ?, ?)",
                        (player_id, quest_id, now()))
    except sqlite3.IntegrityError as e:
        raise AppError(friendly(e)) from e
    return q


def abandon_quest(con, player_id, quest_id):
    """DELETE an accepted quest the player hasn't finished. Completed quests stay on record."""
    with con:
        n = con.execute("DELETE FROM QuestProgress WHERE player_id = ? AND quest_id = ? AND completed_at IS NULL",
                        (player_id, quest_id)).rowcount
    if n == 0:
        raise AppError("Only quests you accepted and haven't completed can be abandoned.")


# ============================================================ leaderboards
def lift_board(con, exercise_id):
    """Per-lift leaderboard from View_LiftRankBoard (DENSE_RANK on rank_order)."""
    return con.execute(
        """SELECT * FROM View_LiftRankBoard WHERE exercise_id = ?
           ORDER BY place, ranked_since, username""", (exercise_id,)).fetchall()


def xp_board(con):
    """Profile XP leaderboard with DENSE_RANK."""
    return con.execute(
        """SELECT DENSE_RANK() OVER (ORDER BY total_xp DESC) AS place,
                  player_id, username, total_xp, profile_level, best_tier, best_division
           FROM View_PlayerProfile ORDER BY place, username""").fetchall()


def volume_board(con, days=7):
    """Most weight moved in the last N days (JOIN + GROUP BY + HAVING)."""
    since = (date.today() - timedelta(days=int(days))).isoformat()
    return con.execute(
        """SELECT P.player_id, P.username,
                  COUNT(DISTINCT W.session_id) AS sessions,
                  SUM(S.reps_completed * S.weight_lbs) AS volume,
                  SUM(S.xp_earned) AS xp
           FROM Players P
           JOIN WorkoutSessions W ON W.player_id = P.player_id
           JOIN SetLogs S ON S.session_id = W.session_id
           WHERE W.started_at >= ?
           GROUP BY P.player_id
           HAVING SUM(S.reps_completed) > 0
           ORDER BY volume DESC""", (since,)).fetchall()


# ============================================================ coach: roster
def coach_roster(con, coach_id):
    """The coach's players with activity aggregates (subqueries per player)."""
    return con.execute(
        """SELECT V.*,
                  (SELECT COUNT(*) FROM WorkoutSessions W
                   WHERE W.player_id = V.player_id AND W.coach_comment IS NULL
                     AND W.started_at >= date('now', 'localtime', '-14 days')) AS to_review,
                  (SELECT COUNT(*) FROM Goals G WHERE G.player_id = V.player_id AND G.status = 'ACTIVE') AS active_goals,
                  (SELECT ROUND(AVG(W.coach_rating), 1) FROM WorkoutSessions W
                   WHERE W.player_id = V.player_id AND W.coach_rating IS NOT NULL) AS avg_rating
           FROM View_PlayerProfile V
           WHERE V.coach_id = ?
           ORDER BY V.username""", (coach_id,)).fetchall()


def unassigned_players(con):
    return con.execute("SELECT * FROM View_PlayerProfile WHERE coach_id IS NULL ORDER BY username").fetchall()


def claim_player(con, coach_id, player_id):
    """UPDATE: add a player without a coach to this coach's roster."""
    get_coach(con, coach_id)
    with con:
        n = con.execute("UPDATE Players SET coach_id = ? WHERE player_id = ? AND coach_id IS NULL",
                        (coach_id, player_id)).rowcount
    if n == 0:
        raise AppError("That player already has a coach.")


def release_player(con, coach_id, player_id):
    """UPDATE: remove a player from this coach's roster and cancel the coach's active goals for them."""
    with con:
        n = con.execute("UPDATE Players SET coach_id = NULL WHERE player_id = ? AND coach_id = ?",
                        (player_id, coach_id)).rowcount
        if n == 0:
            raise AppError("That player isn't on your roster.")
        con.execute("DELETE FROM Goals WHERE coach_id = ? AND player_id = ? AND status = 'ACTIVE'",
                    (coach_id, player_id))


def coached_player(con, coach_id, player_id):
    p = get_player(con, player_id)
    if p["coach_id"] != coach_id:
        raise AppError(f"{p['username']} isn't on your roster.")
    return p


def give_feedback(con, coach_id, session_id, comment, rating):
    """UPDATE a session's coach comment and 1-5 rating (only for the coach's own players)."""
    comment = (comment or "").strip()
    if not comment:
        raise AppError("Write a comment before saving feedback.")
    try:
        with con:
            n = con.execute(
                """UPDATE WorkoutSessions SET coach_comment = ?, coach_rating = ?
                   WHERE session_id = ?
                     AND player_id IN (SELECT player_id FROM Players WHERE coach_id = ?)""",
                (comment, rating, session_id, coach_id)).rowcount
    except sqlite3.IntegrityError as e:
        raise AppError("Rating must be between 1 and 5.") from e
    if n == 0:
        raise AppError("That session isn't from one of your players.")


def sessions_to_review(con, coach_id, limit=20):
    """Recent sessions from the coach's players that have no feedback yet."""
    return con.execute(
        """SELECT * FROM View_SessionSummary
           WHERE coach_id = ? AND coach_comment IS NULL
           ORDER BY started_at DESC LIMIT ?""", (coach_id, limit)).fetchall()


# ============================================================ coach: goals
def expire_goals(con):
    """UPDATE goals whose due date has passed without being met."""
    with con:
        con.execute("UPDATE Goals SET status = 'EXPIRED' WHERE status = 'ACTIVE' AND due_date < ?", (today(),))


def player_goals(con, player_id):
    return con.execute(
        """SELECT G.*, E.exercise_name, C.first_name || ' ' || C.last_name AS coach_name
           FROM Goals G
           JOIN Exercises E ON E.exercise_id = G.exercise_id
           JOIN Coaches C ON C.coach_id = G.coach_id
           WHERE G.player_id = ?
           ORDER BY G.status <> 'ACTIVE', G.due_date DESC""", (player_id,)).fetchall()


def send_goal(con, coach_id, player_id, exercise_id, weight, reps, sets, due_date, message=None):
    """INSERT a goal for one of the coach's players."""
    coached_player(con, coach_id, player_id)
    due_date = check_date(due_date, "Due date")
    if due_date < today():
        raise AppError("The due date can't be in the past.")
    try:
        with con:
            cur = con.execute(
                """INSERT INTO Goals (coach_id, player_id, exercise_id, target_weight_lbs, target_reps,
                                      target_sets, due_date, message)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (coach_id, player_id, int(exercise_id), float(weight), int(reps), int(sets), due_date,
                 (message or "").strip() or None))
    except sqlite3.IntegrityError as e:
        raise AppError(friendly(e)) from e
    return cur.lastrowid


def cancel_goal(con, coach_id, goal_id):
    """DELETE one of the coach's goals that is still ACTIVE."""
    with con:
        n = con.execute("DELETE FROM Goals WHERE goal_id = ? AND coach_id = ? AND status = 'ACTIVE'",
                        (goal_id, coach_id)).rowcount
    if n == 0:
        raise AppError("Only your own active goals can be cancelled.")


# ============================================================ coach: quests
def quest_overview(con):
    """Every quest with acceptance and completion counts (LEFT JOIN + GROUP BY)."""
    return con.execute(
        """SELECT Q.*, COUNT(QP.player_id) AS accepted, COUNT(QP.completed_at) AS completed,
                  CASE WHEN Q.end_date < ? THEN 'Ended'
                       WHEN Q.start_date > ? THEN 'Upcoming' ELSE 'Running' END AS state
           FROM Quests Q LEFT JOIN QuestProgress QP ON QP.quest_id = Q.quest_id
           GROUP BY Q.quest_id
           ORDER BY Q.end_date DESC, Q.title""", (today(), today())).fetchall()


def create_quest(con, title, quest_type, target_value, xp_reward, start_date, end_date):
    """INSERT a quest. CHECK constraints reject bad types and end dates before start dates."""
    title = (title or "").strip()
    if not title:
        raise AppError("Give the quest a title.")
    if quest_type not in QUEST_TYPES:
        raise AppError("Unknown quest type.")
    if float(target_value) <= 0 or int(xp_reward) <= 0:
        raise AppError("Target and XP reward must be positive.")
    start_date, end_date = check_date(start_date, "Start date"), check_date(end_date, "End date")
    try:
        with con:
            cur = con.execute(
                """INSERT INTO Quests (title, quest_type, target_value, xp_reward, start_date, end_date)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (title, quest_type, float(target_value), int(xp_reward), start_date, end_date))
    except sqlite3.IntegrityError as e:
        raise AppError("The end date must be on or after the start date.") from e
    return cur.lastrowid


def delete_quest(con, quest_id):
    """DELETE a quest only if no player has accepted it (NOT EXISTS)."""
    with con:
        n = con.execute(
            """DELETE FROM Quests WHERE quest_id = ?
               AND NOT EXISTS (SELECT 1 FROM QuestProgress QP WHERE QP.quest_id = Quests.quest_id)""",
            (quest_id,)).rowcount
    if n == 0:
        raise AppError("Quests that players have accepted can't be deleted.")


# ============================================================ coach: analytics
def weekly_volume(con, coach_id, weeks=4):
    """Weekly volume per player for the last N weeks, with the change from the
    previous week (GROUP BY week, then LAG window function)."""
    since = (date.today() - timedelta(weeks=int(weeks))).isoformat()
    return con.execute(
        """
        WITH Weekly AS (
            SELECT P.player_id, P.username,
                   date(W.started_at, 'weekday 0', '-6 days') AS week_of,
                   COUNT(DISTINCT W.session_id) AS sessions,
                   SUM(S.reps_completed * S.weight_lbs) AS volume
            FROM Players P
            JOIN WorkoutSessions W ON W.player_id = P.player_id
            JOIN SetLogs S ON S.session_id = W.session_id
            WHERE P.coach_id = ? AND W.started_at >= ?
            GROUP BY P.player_id, week_of
        )
        SELECT *, volume - LAG(volume) OVER (PARTITION BY player_id ORDER BY week_of) AS change
        FROM Weekly
        ORDER BY username, week_of
        """, (coach_id, since)).fetchall()


def inactive_players(con, coach_id, days=14):
    """The coach's players with no workout in the last N days (NOT EXISTS)."""
    since = (date.today() - timedelta(days=int(days))).isoformat()
    return con.execute(
        """SELECT P.player_id, P.username, V.last_session, V.sessions_logged,
                  CAST(julianday(?) - julianday(V.last_session) AS INTEGER) AS days_since
           FROM Players P JOIN View_PlayerProfile V ON V.player_id = P.player_id
           WHERE P.coach_id = ?
             AND NOT EXISTS (SELECT 1 FROM WorkoutSessions W
                             WHERE W.player_id = P.player_id AND W.started_at >= ?)
           ORDER BY V.last_session""", (today(), coach_id, since)).fetchall()


def rank_distribution(con, coach_id):
    """How many of the coach's players sit in each tier on each lift (CASE pivot)."""
    return con.execute(
        """SELECT E.exercise_name,
                  SUM(CASE WHEN R.tier_name = 'IRON' THEN 1 ELSE 0 END) AS iron,
                  SUM(CASE WHEN R.tier_name = 'BRONZE' THEN 1 ELSE 0 END) AS bronze,
                  SUM(CASE WHEN R.tier_name = 'SILVER' THEN 1 ELSE 0 END) AS silver,
                  SUM(CASE WHEN R.tier_name = 'GOLD' THEN 1 ELSE 0 END) AS gold,
                  SUM(CASE WHEN R.tier_name = 'PLATINUM' THEN 1 ELSE 0 END) AS platinum,
                  SUM(CASE WHEN R.tier_name IN ('DIAMOND', 'MYTHIC') THEN 1 ELSE 0 END) AS diamond_plus
           FROM PlayerLiftRanks PLR
           JOIN Players P ON P.player_id = PLR.player_id
           JOIN Ranks R ON R.rank_id = PLR.rank_id
           JOIN Exercises E ON E.exercise_id = PLR.exercise_id
           WHERE P.coach_id = ?
           GROUP BY E.exercise_id
           ORDER BY E.exercise_id""", (coach_id,)).fetchall()


# ============================================================ rank ladders and exercises
def ladder(con, exercise_id):
    """The rank ladder for one lift (RankRequirements JOIN Ranks)."""
    return con.execute(
        """SELECT R.rank_id, R.tier_name, R.division, R.rank_order, R.promotion_xp,
                  RR.weight_bw_ratio, RR.required_reps, RR.required_sets,
                  (SELECT COUNT(*) FROM PlayerLiftRanks PLR
                   WHERE PLR.exercise_id = RR.exercise_id AND PLR.rank_id = R.rank_id) AS players_here
           FROM RankRequirements RR JOIN Ranks R ON R.rank_id = RR.rank_id
           WHERE RR.exercise_id = ?
           ORDER BY R.rank_order""", (exercise_id,)).fetchall()


def add_exercise(con, name, movement_type, xp_multiplier, is_bodyweight, start_ratio, top_ratio):
    """INSERT a new lift and generate its whole ladder with one INSERT ... SELECT over Ranks.

    Weighted lifts need 3 x 5 at a body-weight multiple that rises evenly from
    start_ratio (Iron 2) to top_ratio (Mythic). Bodyweight lifts need 3 sets of
    1 to 20 reps. trg_Exercises_StartAtIron then puts every player at Iron 1 on it.
    """
    name = (name or "").strip()
    if not name:
        raise AppError("Give the exercise a name.")
    if movement_type not in ("COMPOUND", "ISOLATION"):
        raise AppError("Movement type must be COMPOUND or ISOLATION.")
    bw = 1 if is_bodyweight else 0
    lo, hi = (0.0, 0.0) if bw else (float(start_ratio), float(top_ratio))
    if not bw and not 0 < lo < hi:
        raise AppError("Ratios must be positive and the top ratio must be larger.")
    try:
        with con:
            ex_id = con.execute(
                "INSERT INTO Exercises (exercise_name, movement_type, xp_multiplier, is_bodyweight) VALUES (?, ?, ?, ?)",
                (name, movement_type, float(xp_multiplier), bw)).lastrowid
            con.execute(
                """INSERT INTO RankRequirements (exercise_id, rank_id, weight_bw_ratio, required_reps, required_sets)
                   SELECT ?, R.rank_id,
                          CASE WHEN ? = 1 THEN 0
                               ELSE ROUND(? + (? - ?) * (R.rank_order - 2) / 17.0, 2) END,
                          CASE WHEN ? = 1 THEN 1 + CAST(ROUND((R.rank_order - 2) * 19 / 17.0) AS INTEGER)
                               ELSE 5 END,
                          3
                   FROM Ranks R WHERE R.rank_order >= 2""",
                (ex_id, bw, lo, hi, lo, bw))
    except sqlite3.IntegrityError as e:
        raise AppError(friendly(e)) from e
    return ex_id


def delete_exercise(con, exercise_id):
    """DELETE a lift nobody has logged a set for. Its ladder and Iron 1 rows go with it
    (ON DELETE CASCADE); SetLogs and Goals use ON DELETE RESTRICT, so a lift with
    history is protected by the database itself."""
    try:
        with con:
            n = con.execute("DELETE FROM Exercises WHERE exercise_id = ?", (exercise_id,)).rowcount
    except sqlite3.IntegrityError as e:
        raise AppError("Players have logged sets or have goals on that lift, so it can't be deleted.") from e
    if n == 0:
        raise AppError(f"No exercise with id {exercise_id}.")
