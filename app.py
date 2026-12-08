"""GymLadder web app (Flask).

The interactive menu: pick a player or coach on the home page, then use the
navigation bar to choose an operation. Every page calls a function in db.py,
which runs parameterized SQL against Checkpoint3-dbase.sqlite3. The
"Show SQL" drawer at the bottom of each page lists the exact statements and
bound values that page ran.

Run:
    pip install -r requirements.txt
    python app.py              # then open http://127.0.0.1:5000
"""
import os

from flask import Flask, abort, flash, g, redirect, render_template, request, url_for

import db

app = Flask(__name__)
app.secret_key = os.environ.get("GYMLADDER_SECRET", "cse111-local-demo")
LAST_ACTION_SQL = []   # statements from the most recent form submission (single-user local app)


# ------------------------------------------------------------------ plumbing
def con():
    if "con" not in g:
        g.con = db.connect()
    return g.con


@app.teardown_appcontext
def close_con(_exc):
    c = g.pop("con", None)
    if c is not None:
        c.close()


@app.errorhandler(db.AppError)
def app_error(e):
    if "con" in g:
        LAST_ACTION_SQL[:] = list(g.con.log)
    flash(str(e), "error")
    return redirect(request.referrer or url_for("index"))


@app.context_processor
def helpers():
    last_action = LAST_ACTION_SQL[:]   # shown once, on the page right after the action
    LAST_ACTION_SQL.clear()
    return {
        "rank_label": db.rank_label,
        "tier_class": lambda tier: "tier-" + (tier or "iron").lower(),
        "level_for": db.level_for,
        "xp_per_level": db.XP_PER_LEVEL,
        "w": lambda x: f"{x:g}" if x is not None else "-",
        "quest_units": db.QUEST_TYPES,
        "sql_log": lambda: list(g.con.log) if "con" in g else [],
        "last_action_sql": last_action,
        "today": db.today(),
    }


def done(message, target):
    """After a form submission: keep its SQL for the drawer, flash, and redirect (POST/redirect/GET)."""
    LAST_ACTION_SQL[:] = list(con().log)
    if message:
        flash(message, "ok")
    return redirect(target)


def form_int(name, default=None):
    value = request.form.get(name, "").strip()
    if value == "":
        return default
    try:
        return int(value)
    except ValueError:
        raise db.AppError(f"{name.replace('_', ' ').capitalize()} must be a whole number.")


def form_float(name, default=None):
    value = request.form.get(name, "").strip()
    if value == "":
        return default
    try:
        return float(value)
    except ValueError:
        raise db.AppError(f"{name.replace('_', ' ').capitalize()} must be a number.")


def arg_or_none(name):
    value = request.args.get(name, "").strip()
    return value or None


def player_or_404(pid):
    try:
        return db.get_player(con(), pid)
    except db.AppError:
        abort(404)


def coach_or_404(cid):
    try:
        return db.get_coach(con(), cid)
    except db.AppError:
        abort(404)


# ------------------------------------------------------------------ home
@app.route("/")
def index():
    db.expire_goals(con())
    return render_template("index.html", players=db.list_players(con()), coaches=db.list_coaches(con()))


@app.route("/players/new", methods=["POST"])
def new_player():
    pid = db.create_player(con(), request.form.get("username"), request.form.get("email"),
                           form_float("body_weight_lbs", 0))
    return done("Welcome to GymLadder! Every lift starts at Iron 1.", url_for("player_profile", pid=pid))


# ------------------------------------------------------------------ player
@app.route("/player/<int:pid>")
def player_profile(pid):
    p = player_or_404(pid)
    c = con()
    return render_template("player_profile.html", p=p, lifts=db.lift_progress(c, pid),
                           closest=db.closest_rank_ups(c, pid)[:4], records=db.personal_records(c, pid),
                           quests=db.my_quests(c, pid), goals=db.player_goals(c, pid), feedback=db.recent_feedback(c, pid),
                           active="profile")


@app.route("/player/<int:pid>/body-weight", methods=["POST"])
def update_body_weight(pid):
    db.update_body_weight(con(), pid, form_float("body_weight_lbs", 0))
    return done("Body weight updated. Rank requirements now scale to it.", url_for("player_profile", pid=pid))


@app.route("/player/<int:pid>/delete", methods=["POST"])
def delete_player(pid):
    p = player_or_404(pid)
    if request.form.get("confirm", "").strip() != p["username"]:
        raise db.AppError("Type the username exactly to confirm deleting the account.")
    db.delete_player(con(), pid)
    return done(f"Deleted {p['username']} and all of their workouts.", url_for("index"))


@app.route("/player/<int:pid>/log", methods=["GET", "POST"])
def log_workout(pid):
    p = player_or_404(pid)
    if request.method == "GET":
        return render_template("log_workout.html", p=p, exercises=db.list_exercises(con()), active="log")
    sets = []
    for ex_id, reps, weight in zip(request.form.getlist("exercise_id"), request.form.getlist("reps"),
                                   request.form.getlist("weight")):
        if ex_id and reps.strip():
            try:
                sets.append((int(ex_id), int(reps), float(weight or 0)))
            except ValueError:
                raise db.AppError("Reps must be whole numbers and weight must be a number.")
    result = db.log_workout(con(), pid, sets, duration_minutes=form_int("duration"),
                            notes=request.form.get("notes", "").strip() or None)
    return render_template("session_result.html", p=db.get_player(con(), pid), r=result, active="log")


@app.route("/player/<int:pid>/history")
def history(pid):
    p = player_or_404(pid)
    c = con()
    f = {"exercise_id": request.args.get("exercise", type=int), "date_from": arg_or_none("from"),
         "date_to": arg_or_none("to")}
    sessions = db.session_history(c, pid, **f)
    return render_template("history.html", p=p, cards=db.session_cards(c, sessions),
                           totals=db.history_totals(c, pid, **f), f=f, exercises=db.list_exercises(c),
                           active="history")


@app.route("/player/<int:pid>/session/<int:sid>/delete", methods=["POST"])
def delete_session(pid, sid):
    xp = db.delete_session(con(), pid, sid)
    return done(f"Workout deleted ({xp} XP removed). Ranks you earned stay.", url_for("history", pid=pid))


@app.route("/player/<int:pid>/quests")
def quests(pid):
    p = player_or_404(pid)
    return render_template("quests.html", p=p, mine=db.my_quests(con(), pid),
                           available=db.available_quests(con(), pid), active="quests")


@app.route("/player/<int:pid>/quests/<int:qid>/accept", methods=["POST"])
def accept_quest(pid, qid):
    q = db.accept_quest(con(), pid, qid)
    return done(f"Accepted \"{q['title']}\". Progress counts from now.", url_for("quests", pid=pid))


@app.route("/player/<int:pid>/quests/<int:qid>/abandon", methods=["POST"])
def abandon_quest(pid, qid):
    db.abandon_quest(con(), pid, qid)
    return done("Quest abandoned.", url_for("quests", pid=pid))


@app.route("/player/<int:pid>/leaderboard")
def leaderboard(pid):
    p = player_or_404(pid)
    c = con()
    exs = db.list_exercises(c)
    ex_id = request.args.get("exercise", type=int) or exs[0]["exercise_id"]
    days = request.args.get("days", type=int) or 7
    return render_template("leaderboard.html", p=p, exercises=exs, ex_id=ex_id, days=days,
                           rank_board=db.lift_board(c, ex_id), xp_board=db.xp_board(c),
                           volume_board=db.volume_board(c, days), active="leaderboard")


# ------------------------------------------------------------------ coach
@app.route("/coach/<int:cid>")
def coach_roster(cid):
    c = coach_or_404(cid)
    db.expire_goals(con())
    return render_template("coach_roster.html", c=c, roster=db.coach_roster(con(), cid),
                           unassigned=db.unassigned_players(con()), to_review=db.sessions_to_review(con(), cid, 8),
                           active="roster")


@app.route("/coach/<int:cid>/claim/<int:pid>", methods=["POST"])
def claim_player(cid, pid):
    db.claim_player(con(), cid, pid)
    return done("Player added to your roster.", url_for("coach_roster", cid=cid))


@app.route("/coach/<int:cid>/release/<int:pid>", methods=["POST"])
def release_player(cid, pid):
    db.release_player(con(), cid, pid)
    return done("Player removed from your roster. Their active goals from you were cancelled.",
                url_for("coach_roster", cid=cid))


@app.route("/coach/<int:cid>/player/<int:pid>")
def coach_player(cid, pid):
    c = coach_or_404(cid)
    p = db.coached_player(con(), cid, pid)
    sessions = db.session_history(con(), pid, limit=12)
    return render_template("coach_player.html", c=c, p=p, lifts=db.lift_progress(con(), pid),
                           closest=db.closest_rank_ups(con(), pid), goals=db.player_goals(con(), pid),
                           cards=db.session_cards(con(), sessions), exercises=db.list_exercises(con()),
                           active="roster")


@app.route("/coach/<int:cid>/session/<int:sid>/feedback", methods=["POST"])
def give_feedback(cid, sid):
    db.give_feedback(con(), cid, sid, request.form.get("comment"), form_int("rating"))
    pid = db.session_player(con(), sid)
    back = request.form.get("back") or url_for("coach_player", cid=cid, pid=pid) + f"#session-{sid}"
    return done("Feedback saved.", back)


@app.route("/coach/<int:cid>/player/<int:pid>/goal", methods=["POST"])
def send_goal(cid, pid):
    db.send_goal(con(), cid, pid, form_int("exercise_id"), form_float("target_weight_lbs", 0),
                 form_int("target_reps"), form_int("target_sets"), request.form.get("due_date", ""),
                 request.form.get("message"))
    return done("Goal sent.", url_for("coach_player", cid=cid, pid=pid))


@app.route("/coach/<int:cid>/goal/<int:gid>/cancel", methods=["POST"])
def cancel_goal(cid, gid):
    db.cancel_goal(con(), cid, gid)
    return done("Goal cancelled.", request.referrer or url_for("coach_roster", cid=cid))


@app.route("/coach/<int:cid>/quests", methods=["GET", "POST"])
def coach_quests(cid):
    c = coach_or_404(cid)
    if request.method == "POST":
        db.create_quest(con(), request.form.get("title"), request.form.get("quest_type"),
                        form_float("target_value", 0), form_int("xp_reward", 0),
                        request.form.get("start_date", ""), request.form.get("end_date", ""))
        return done("Quest created. Players can accept it now.", url_for("coach_quests", cid=cid))
    return render_template("coach_quests.html", c=c, quests=db.quest_overview(con()), active="quests")


@app.route("/coach/<int:cid>/quests/<int:qid>/delete", methods=["POST"])
def delete_quest(cid, qid):
    db.delete_quest(con(), qid)
    return done("Quest deleted.", url_for("coach_quests", cid=cid))


@app.route("/coach/<int:cid>/analytics")
def coach_analytics(cid):
    c = coach_or_404(cid)
    weeks = min(max(request.args.get("weeks", type=int) or 4, 1), 12)
    days = min(max(request.args.get("days", type=int) or 14, 1), 365)
    return render_template("coach_analytics.html", c=c, weeks=weeks, days=days,
                           weekly=db.weekly_volume(con(), cid, weeks), inactive=db.inactive_players(con(), cid, days),
                           dist=db.rank_distribution(con(), cid), active="analytics")


@app.route("/coach/<int:cid>/ladders", methods=["GET", "POST"])
def coach_ladders(cid):
    c = coach_or_404(cid)
    if request.method == "POST":
        ex_id = db.add_exercise(con(), request.form.get("exercise_name"), request.form.get("movement_type"),
                                form_float("xp_multiplier", 1.0), request.form.get("is_bodyweight") == "1",
                                form_float("start_ratio", 0), form_float("top_ratio", 0))
        return done("Exercise added with an 18-step ladder. Every player starts it at Iron 1.",
                    url_for("coach_ladders", cid=cid, exercise=ex_id))
    exs = db.list_exercises(con())
    ex_id = request.args.get("exercise", type=int) or exs[0]["exercise_id"]
    ex = db.get_exercise(con(), ex_id)
    return render_template("coach_ladders.html", c=c, exercises=exs, ex=ex, ladder=db.ladder(con(), ex_id),
                           active="ladders")


@app.route("/coach/<int:cid>/exercise/<int:eid>/delete", methods=["POST"])
def delete_exercise(cid, eid):
    db.delete_exercise(con(), eid)
    return done("Exercise deleted.", url_for("coach_ladders", cid=cid))


if __name__ == "__main__":
    app.run(debug=True)
