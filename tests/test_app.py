"""Integration tests: every menu operation, run against a throwaway copy of the database.

Run from the project folder:  python -m unittest discover tests -v
"""
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TMP = tempfile.mkdtemp()
TEST_DB = os.path.join(TMP, "test.sqlite3")
shutil.copy(os.path.join(ROOT, "Checkpoint3-dbase.sqlite3"), TEST_DB)
os.environ["GYMLADDER_DB"] = TEST_DB
sys.path.insert(0, ROOT)

import db          # noqa: E402  (imported after GYMLADDER_DB is set)
from app import app  # noqa: E402

TOMORROW = (date.today() + timedelta(days=1)).isoformat()
NEXT_WEEK = (date.today() + timedelta(days=7)).isoformat()


class DataLayerTests(unittest.TestCase):
    def setUp(self):
        self.con = db.connect(TEST_DB)

    def tearDown(self):
        self.con.close()

    def test_new_player_starts_at_iron_1_on_every_lift(self):
        pid = db.create_player(self.con, "test_iron", "iron@test.com", 170)
        ranks = {r["rank_id"] for r in self.con.execute("SELECT rank_id FROM PlayerLiftRanks WHERE player_id = ?", (pid,))}
        n = self.con.execute("SELECT COUNT(*) FROM PlayerLiftRanks WHERE player_id = ?", (pid,)).fetchone()[0]
        self.assertEqual(ranks, {1})
        self.assertEqual(n, len(db.list_exercises(self.con)))

    def test_duplicate_username_is_rejected(self):
        with self.assertRaises(db.AppError):
            db.create_player(self.con, "ironmike", "other@test.com", 170)

    def test_log_workout_awards_xp_ranks_and_goal(self):
        # liftlena (135 lb): coach goal bench 3x5 @ 100; Barbell Row Bronze 3 needs 3x5 @ 92
        before = db.get_player(self.con, 2)["total_xp"]
        r = db.log_workout(self.con, 2, [(1, 5, 100)] * 3 + [(5, 5, 95)] * 3, duration_minutes=50)
        self.assertGreater(r["xp_after"], before)
        self.assertIn("Barbell Row", [p["exercise"] for p in r["promotions"]])
        self.assertIn("Barbell Bench Press", [g["exercise_name"] for g in r["goals"]])
        xp_rows = self.con.execute("SELECT COUNT(*) FROM SetLogs WHERE session_id = ? AND xp_earned > 0",
                                   (r["session_id"],)).fetchone()[0]
        self.assertEqual(xp_rows, 6)

    def test_ranks_never_drop(self):
        with self.assertRaises(Exception):
            with self.con:
                self.con.execute("UPDATE PlayerLiftRanks SET rank_id = 1 WHERE player_id = 1 AND exercise_id = 1")

    def test_bad_set_is_rejected_and_rolled_back(self):
        n = self.con.execute("SELECT COUNT(*) FROM WorkoutSessions").fetchone()[0]
        with self.assertRaises(db.AppError):
            db.log_workout(self.con, 1, [(1, 5, 100), (999, 5, 100)])   # unknown exercise -> FK error
        self.assertEqual(n, self.con.execute("SELECT COUNT(*) FROM WorkoutSessions").fetchone()[0])

    def test_injection_text_is_stored_as_plain_data(self):
        evil = "x'); DROP TABLE Players; --"
        pid = db.create_player(self.con, evil, "evil@test.com", 150)
        self.assertEqual(db.get_player(self.con, pid)["username"], evil)
        self.assertGreater(self.con.execute("SELECT COUNT(*) FROM Players").fetchone()[0], 1)

    def test_quest_accept_progress_abandon(self):
        pid = db.create_player(self.con, "quester", "q@test.com", 160)
        qid = db.create_quest(self.con, "Test One Session", "SESSION_COUNT", 1, 100, db.today(), NEXT_WEEK)
        db.accept_quest(self.con, pid, qid)
        r = db.log_workout(self.con, pid, [(2, 5, 135)] * 3)
        self.assertIn("Test One Session", [q["title"] for q in r["quests"]])
        with self.assertRaises(db.AppError):
            db.abandon_quest(self.con, pid, qid)          # completed quests stay
        with self.assertRaises(db.AppError):
            db.delete_quest(self.con, qid)                # accepted quests can't be deleted

    def test_coach_goal_send_and_cancel(self):
        gid = db.send_goal(self.con, 1, 1, 3, 400, 5, 3, NEXT_WEEK, "test")
        db.cancel_goal(self.con, 1, gid)
        with self.assertRaises(db.AppError):
            db.send_goal(self.con, 2, 1, 3, 400, 5, 3, NEXT_WEEK)   # not coach 2's player

    def test_add_exercise_builds_ladder(self):
        ex = db.add_exercise(self.con, "Test Front Squat", "COMPOUND", 1.5, False, 0.4, 2.2)
        steps = db.ladder(self.con, ex)
        self.assertEqual(len(steps), 18)
        self.assertAlmostEqual(steps[0]["weight_bw_ratio"], 0.4)
        self.assertAlmostEqual(steps[-1]["weight_bw_ratio"], 2.2)
        db.delete_exercise(self.con, ex)

    def test_analytics_queries_run(self):
        self.assertTrue(db.weekly_volume(self.con, 1, 4))
        self.assertEqual(len(db.rank_distribution(self.con, 1)), len(db.list_exercises(self.con)))
        db.inactive_players(self.con, 1, 14)
        self.assertTrue(db.closest_rank_ups(self.con, 1))
        self.assertTrue(db.personal_records(self.con, 1))


class WebTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def get_ok(self, url):
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200, url)
        return r.get_data(as_text=True)

    def test_every_page_renders(self):
        for url in ["/", "/player/1", "/player/1/log", "/player/1/history", "/player/1/history?exercise=2&from=2026-11-01",
                    "/player/1/quests", "/player/1/leaderboard?exercise=6&days=30", "/player/10",
                    "/coach/1", "/coach/1/player/1", "/coach/1/quests", "/coach/1/analytics?weeks=8&days=30",
                    "/coach/1/ladders?exercise=6"]:
            self.get_ok(url)

    def test_show_sql_drawer_lists_parameters(self):
        html = self.get_ok("/player/1/history?exercise=2")
        self.assertIn("Show SQL", html)
        self.assertIn("? values", html)

    def test_log_workout_form(self):
        r = self.client.post("/player/7/log", data={"exercise_id": ["7", "7", "7"], "reps": ["5", "5", "5"],
                                                     "weight": ["70", "70", "70"], "duration": "40", "notes": "test"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("Workout saved", r.get_data(as_text=True))

    def test_invalid_input_shows_error_not_crash(self):
        r = self.client.post("/player/7/log", data={"exercise_id": ["7"], "reps": ["five"], "weight": ["70"]},
                             headers={"Referer": "/player/7/log"}, follow_redirects=True)
        self.assertIn("whole numbers", r.get_data(as_text=True))
        r = self.client.post("/coach/1/quests", data={"title": "Bad dates", "quest_type": "TOTAL_REPS",
                                                      "target_value": "10", "xp_reward": "10",
                                                      "start_date": NEXT_WEEK, "end_date": TOMORROW},
                             follow_redirects=True)
        self.assertIn("end date", r.get_data(as_text=True))

    def test_coach_flows(self):
        self.assertEqual(self.client.post("/coach/2/claim/4").status_code, 302)
        self.assertEqual(self.client.post("/coach/2/release/4").status_code, 302)
        con = db.connect(TEST_DB)
        sid = db.session_history(con, 1, limit=1)[0]["session_id"]
        con.close()
        r = self.client.post(f"/coach/1/session/{sid}/feedback", data={"comment": "Nice", "rating": "4"},
                             follow_redirects=True)
        self.assertIn("Feedback saved", r.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
