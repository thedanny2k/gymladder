-- ============================================================================
-- CSE 111 Fall 2026: Project Checkpoint 3 Script
-- Project Title: GymLadder: Fun Interactive Fitness Logging App
-- Team Members: Yuman Li, Danny Yang
-- File: Checkpoint3-script.sql
--
-- Run once against a fresh copy of Checkpoint3-dbase.sqlite3:
--     sqlite3 Checkpoint3-dbase.sqlite3
--     .read Checkpoint3-script.sql
-- Section 1 re-creates the views and triggers (they are already in the
-- database; DROP ... IF EXISTS makes that safe). Sections 2 and 3 are the SQL
-- the application runs, with sample values written where the application
-- passes ? parameters. Section 3 changes data, so run it on a fresh copy
-- (python build_db.py rebuilds the database).
-- ============================================================================

-- ============================================================================
-- CHANGES SINCE CHECKPOINT 2
-- ============================================================================
-- 1. Tables and indexes: the 11 tables and 5 indexes are unchanged.
-- 2. View_PlayerProfile changed (Statement 01): "Active" now means a workout in
--    the last 14 days, measured from today, instead of since a fixed date, and
--    the view adds the columns the application displays.
-- 3. Views added (Statements 02 to 05): View_LiftProgress, View_LiftRankBoard,
--    View_SessionSummary and View_QuestProgress.
-- 4. Triggers added (Statements 06 to 08 and 10): trg_Players_StartAtIron,
--    trg_Exercises_StartAtIron, trg_PlayerLiftRanks_NoDemotion and
--    trg_SetLogs_CheckGoals. trg_SetLogs_AwardXPAndRankUp is unchanged
--    (Statement 09).
-- 5. Sample data rebuilt by build_db.py and extended to 2026-12-05:
--    12 players, 3 coaches, 218 workouts, 2,229 sets, 10 quests, 12 goals.
--    Every workout was logged through the application's data layer, so the
--    triggers awarded every set's XP, rank-up and coach goal.
-- 6. Application layer: every statement the app runs is in db.py and binds
--    user input to ? placeholders. Sections 2 and 3 list them by menu option.
-- ============================================================================

-- ============================================================================
-- MEMBER CONTRIBUTIONS SUMMARY (GROUPED AT THE TOP)
-- ============================================================================
-- SECTION 1: VIEWS AND TRIGGERS
-- Statement 01: Danny Yang: 50%, Yuman Li: 50%
-- Statement 02: Danny Yang: 50%, Yuman Li: 50%
-- Statement 03: Danny Yang: 50%, Yuman Li: 50%
-- Statement 04: Danny Yang: 50%, Yuman Li: 50%
-- Statement 05: Danny Yang: 50%, Yuman Li: 50%
-- Statement 06: Danny Yang: 50%, Yuman Li: 50%
-- Statement 07: Danny Yang: 50%, Yuman Li: 50%
-- Statement 08: Danny Yang: 50%, Yuman Li: 50%
-- Statement 09: Danny Yang: 50%, Yuman Li: 50%
-- Statement 10: Danny Yang: 50%, Yuman Li: 50%
--
-- SECTION 2: APPLICATION RETRIEVAL QUERIES
-- Statement 11: Danny Yang: 50%, Yuman Li: 50%
-- Statement 12: Danny Yang: 50%, Yuman Li: 50%
-- Statement 13: Danny Yang: 50%, Yuman Li: 50%
-- Statement 14: Danny Yang: 50%, Yuman Li: 50%
-- Statement 15: Danny Yang: 50%, Yuman Li: 50%
-- Statement 16: Danny Yang: 50%, Yuman Li: 50%
-- Statement 17: Danny Yang: 50%, Yuman Li: 50%
-- Statement 18: Danny Yang: 50%, Yuman Li: 50%
-- Statement 19: Danny Yang: 50%, Yuman Li: 50%
-- Statement 20: Danny Yang: 50%, Yuman Li: 50%
-- Statement 21: Danny Yang: 50%, Yuman Li: 50%
-- Statement 22: Danny Yang: 50%, Yuman Li: 50%
-- Statement 23: Danny Yang: 50%, Yuman Li: 50%
-- Statement 24: Danny Yang: 50%, Yuman Li: 50%
-- Statement 25: Danny Yang: 50%, Yuman Li: 50%
-- Statement 26: Danny Yang: 50%, Yuman Li: 50%
-- Statement 27: Danny Yang: 50%, Yuman Li: 50%
--
-- SECTION 3: APPLICATION MODIFICATIONS, DEMO SCENARIO
-- Statement 28: Danny Yang: 50%, Yuman Li: 50%
-- Statement 29: Danny Yang: 50%, Yuman Li: 50%
-- Statement 30: Danny Yang: 50%, Yuman Li: 50%
-- Statement 31: Danny Yang: 50%, Yuman Li: 50%
-- Statement 32: Danny Yang: 50%, Yuman Li: 50%
-- Statement 33: Danny Yang: 50%, Yuman Li: 50%
-- Statement 34: Danny Yang: 50%, Yuman Li: 50%
-- Statement 35: Danny Yang: 50%, Yuman Li: 50%
-- Statement 36: Danny Yang: 50%, Yuman Li: 50%
-- Statement 37: Danny Yang: 50%, Yuman Li: 50%
-- Statement 38: Danny Yang: 50%, Yuman Li: 50%
-- Statement 39: Danny Yang: 50%, Yuman Li: 50%
-- Statement 40: Danny Yang: 50%, Yuman Li: 50%
-- Statement 41: Danny Yang: 50%, Yuman Li: 50%
-- Statement 42: Danny Yang: 50%, Yuman Li: 50%
-- Statement 43: Danny Yang: 50%, Yuman Li: 50%
-- Statement 44: Danny Yang: 50%, Yuman Li: 50%
-- Statement 45: Danny Yang: 50%, Yuman Li: 50%
-- Statement 46: Danny Yang: 50%, Yuman Li: 50%
-- Statement 47: Danny Yang: 50%, Yuman Li: 50%
-- Statement 48: Danny Yang: 50%, Yuman Li: 50%
-- Statement 49: Danny Yang: 50%, Yuman Li: 50%
-- ============================================================================

-- Ensure SQLite foreign key constraints are enforced
PRAGMA foreign_keys = ON;

-- Set output format for readability during evaluation
.headers on
.mode column


-- ============================================================================
-- SECTION 1: VIEWS AND TRIGGERS (Statements 01 to 10)
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Statement 01: Player Profile View (CREATE VIEW, changed since Checkpoint 2)
-- Explanation: One row per player with coach, level, sessions, activity status and best rank.
--              Changed: "Active" now means a workout in the last 14 days (relative to today
--              instead of a fixed date), and the view adds the columns the app displays.
--              Used by: menu 2 (profile), the home page and the coach roster.
-- ----------------------------------------------------------------------------
DROP VIEW IF EXISTS View_PlayerProfile;
CREATE VIEW View_PlayerProfile AS
SELECT
    P.player_id,
    P.username,
    P.email,
    P.join_date,
    P.body_weight_lbs,
    P.coach_id,
    COALESCE(C.first_name || ' ' || C.last_name, 'No coach') AS coach_name,
    P.total_xp,
    P.total_xp / 1000 + 1 AS profile_level,
    (SELECT COUNT(*) FROM WorkoutSessions W WHERE W.player_id = P.player_id) AS sessions_logged,
    (SELECT MAX(W.started_at) FROM WorkoutSessions W WHERE W.player_id = P.player_id) AS last_session,
    CASE
        WHEN NOT EXISTS (SELECT 1 FROM WorkoutSessions W WHERE W.player_id = P.player_id) THEN 'Not started'
        WHEN EXISTS (SELECT 1 FROM WorkoutSessions W
                     WHERE W.player_id = P.player_id
                       AND W.started_at >= date('now', 'localtime', '-14 days')) THEN 'Active'
        ELSE 'Inactive'
    END AS activity_status,
    (SELECT COUNT(*) FROM PlayerLiftRanks PLR
     JOIN Ranks R ON R.rank_id = PLR.rank_id
     WHERE PLR.player_id = P.player_id AND R.rank_order >= 7) AS lifts_silver_or_better,
    (SELECT R.tier_name FROM PlayerLiftRanks PLR JOIN Ranks R ON R.rank_id = PLR.rank_id
     WHERE PLR.player_id = P.player_id ORDER BY R.rank_order DESC LIMIT 1) AS best_tier,
    (SELECT R.division FROM PlayerLiftRanks PLR JOIN Ranks R ON R.rank_id = PLR.rank_id
     WHERE PLR.player_id = P.player_id ORDER BY R.rank_order DESC LIMIT 1) AS best_division
FROM Players P
LEFT JOIN Coaches C ON C.coach_id = P.coach_id;

-- ----------------------------------------------------------------------------
-- Statement 02: Lift Progress View (CREATE VIEW)
-- Explanation: Each player's rank on each lift, their best set, and what the next rank needs.
--              The next rank's weight is weight_bw_ratio x body weight, rounded up without
--              CEIL(), which older SQLite builds lack. Used by: menu 2 and the coach player page.
-- ----------------------------------------------------------------------------
DROP VIEW IF EXISTS View_LiftProgress;
CREATE VIEW View_LiftProgress AS
SELECT
    PLR.player_id,
    P.username,
    P.body_weight_lbs,
    E.exercise_id,
    E.exercise_name,
    E.is_bodyweight,
    R.rank_id,
    R.tier_name,
    R.division,
    R.rank_order,
    PLR.ranked_since,
    NR.rank_id AS next_rank_id,
    NR.tier_name AS next_tier,
    NR.division AS next_division,
    NR.promotion_xp AS next_promotion_xp,
    RR.required_sets AS next_sets,
    RR.required_reps AS next_reps,
    RR.weight_bw_ratio AS next_ratio,
    CAST(RR.weight_bw_ratio * P.body_weight_lbs AS INTEGER)
        + (RR.weight_bw_ratio * P.body_weight_lbs > CAST(RR.weight_bw_ratio * P.body_weight_lbs AS INTEGER))
        AS next_weight,
    (SELECT MAX(S.weight_lbs) FROM SetLogs S JOIN WorkoutSessions W ON W.session_id = S.session_id
     WHERE W.player_id = PLR.player_id AND S.exercise_id = PLR.exercise_id) AS best_weight,
    (SELECT MAX(S.reps_completed) FROM SetLogs S JOIN WorkoutSessions W ON W.session_id = S.session_id
     WHERE W.player_id = PLR.player_id AND S.exercise_id = PLR.exercise_id) AS best_reps
FROM PlayerLiftRanks PLR
JOIN Players P ON P.player_id = PLR.player_id
JOIN Exercises E ON E.exercise_id = PLR.exercise_id
JOIN Ranks R ON R.rank_id = PLR.rank_id
LEFT JOIN Ranks NR ON NR.rank_order = R.rank_order + 1
LEFT JOIN RankRequirements RR ON RR.exercise_id = PLR.exercise_id AND RR.rank_id = NR.rank_id;

-- ----------------------------------------------------------------------------
-- Statement 03: Lift Leaderboard View (CREATE VIEW with a Window Function)
-- Explanation: Leaderboard place on each lift with DENSE_RANK() over rank_order, partitioned
--              by exercise. Used by: menu 7 (leaderboards).
-- ----------------------------------------------------------------------------
DROP VIEW IF EXISTS View_LiftRankBoard;
CREATE VIEW View_LiftRankBoard AS
SELECT
    DENSE_RANK() OVER (PARTITION BY exercise_id ORDER BY rank_order DESC) AS place,
    player_id,
    username,
    exercise_id,
    exercise_name,
    is_bodyweight,
    tier_name,
    division,
    rank_order,
    ranked_since,
    best_weight,
    best_reps
FROM View_LiftProgress;

-- ----------------------------------------------------------------------------
-- Statement 04: Session Summary View (CREATE VIEW with Aggregation)
-- Explanation: One row per workout with its set count, reps, volume and XP (LEFT JOIN so an
--              empty session still appears). Used by: menus 4, 9 and 12.
-- ----------------------------------------------------------------------------
DROP VIEW IF EXISTS View_SessionSummary;
CREATE VIEW View_SessionSummary AS
SELECT
    W.session_id,
    W.player_id,
    P.username,
    P.coach_id,
    W.started_at,
    W.duration_minutes,
    W.notes,
    W.coach_comment,
    W.coach_rating,
    COUNT(S.set_number) AS set_count,
    COUNT(DISTINCT S.exercise_id) AS exercise_count,
    COALESCE(SUM(S.reps_completed), 0) AS total_reps,
    COALESCE(SUM(S.reps_completed * S.weight_lbs), 0) AS total_volume,
    COALESCE(SUM(S.xp_earned), 0) AS xp_earned
FROM WorkoutSessions W
JOIN Players P ON P.player_id = W.player_id
LEFT JOIN SetLogs S ON S.session_id = W.session_id
GROUP BY W.session_id;

-- ----------------------------------------------------------------------------
-- Statement 05: Quest Progress View (CREATE VIEW with CASE)
-- Explanation: Progress on every accepted quest. A CASE on quest_type picks the measure:
--              total volume, total reps, sessions, or lifts ranked up inside the quest's
--              window (from acceptance, or the start date if later, to the end date).
--              Used by: menu 6 and quest completion after each workout.
-- ----------------------------------------------------------------------------
DROP VIEW IF EXISTS View_QuestProgress;
CREATE VIEW View_QuestProgress AS
SELECT
    QP.player_id,
    Q.quest_id,
    Q.title,
    Q.quest_type,
    Q.target_value,
    Q.xp_reward,
    Q.start_date,
    Q.end_date,
    QP.accepted_at,
    QP.completed_at,
    CASE Q.quest_type
        WHEN 'TOTAL_VOLUME' THEN
            (SELECT COALESCE(SUM(S.reps_completed * S.weight_lbs), 0)
             FROM SetLogs S JOIN WorkoutSessions W ON W.session_id = S.session_id
             WHERE W.player_id = QP.player_id
               AND W.started_at BETWEEN MAX(Q.start_date, QP.accepted_at) AND Q.end_date || ' 23:59:59')
        WHEN 'TOTAL_REPS' THEN
            (SELECT COALESCE(SUM(S.reps_completed), 0)
             FROM SetLogs S JOIN WorkoutSessions W ON W.session_id = S.session_id
             WHERE W.player_id = QP.player_id
               AND W.started_at BETWEEN MAX(Q.start_date, QP.accepted_at) AND Q.end_date || ' 23:59:59')
        WHEN 'SESSION_COUNT' THEN
            (SELECT COUNT(*) FROM WorkoutSessions W
             WHERE W.player_id = QP.player_id
               AND W.started_at BETWEEN MAX(Q.start_date, QP.accepted_at) AND Q.end_date || ' 23:59:59')
        WHEN 'RANK_UPS' THEN
            (SELECT COUNT(*) FROM PlayerLiftRanks PLR
             WHERE PLR.player_id = QP.player_id AND PLR.rank_id <> 1
               AND PLR.ranked_since BETWEEN MAX(Q.start_date, QP.accepted_at) AND Q.end_date || ' 23:59:59')
    END AS progress
FROM QuestProgress QP
JOIN Quests Q ON Q.quest_id = QP.quest_id;

-- ----------------------------------------------------------------------------
-- Statement 06: Iron 1 for New Players (CREATE TRIGGER)
-- Explanation: After a player is inserted, give them Iron 1 on every exercise.
-- ----------------------------------------------------------------------------
DROP TRIGGER IF EXISTS trg_Players_StartAtIron;
CREATE TRIGGER trg_Players_StartAtIron
AFTER INSERT ON Players
FOR EACH ROW
BEGIN
    INSERT INTO PlayerLiftRanks (player_id, exercise_id, rank_id, ranked_since)
    SELECT NEW.player_id, E.exercise_id, 1, NEW.join_date || ' 00:00:00'
    FROM Exercises E;
END;

-- ----------------------------------------------------------------------------
-- Statement 07: Iron 1 on New Exercises (CREATE TRIGGER)
-- Explanation: After an exercise is inserted, give every player Iron 1 on it.
-- ----------------------------------------------------------------------------
DROP TRIGGER IF EXISTS trg_Exercises_StartAtIron;
CREATE TRIGGER trg_Exercises_StartAtIron
AFTER INSERT ON Exercises
FOR EACH ROW
BEGIN
    INSERT INTO PlayerLiftRanks (player_id, exercise_id, rank_id, ranked_since)
    SELECT P.player_id, NEW.exercise_id, 1, datetime('now', 'localtime')
    FROM Players P;
END;

-- ----------------------------------------------------------------------------
-- Statement 08: Ranks Never Drop (CREATE TRIGGER with RAISE)
-- Explanation: Abort any UPDATE that would lower a lift's rank. To see it, run
--                UPDATE PlayerLiftRanks SET rank_id = 1 WHERE player_id = 1 AND exercise_id = 1;
--              which fails with "Ranks never drop: a lift rank cannot be lowered".
--              (Left out of this script so the script runs without errors.)
-- ----------------------------------------------------------------------------
DROP TRIGGER IF EXISTS trg_PlayerLiftRanks_NoDemotion;
CREATE TRIGGER trg_PlayerLiftRanks_NoDemotion
BEFORE UPDATE OF rank_id ON PlayerLiftRanks
FOR EACH ROW
WHEN (SELECT rank_order FROM Ranks WHERE rank_id = NEW.rank_id)
   < (SELECT rank_order FROM Ranks WHERE rank_id = OLD.rank_id)
BEGIN
    SELECT RAISE(ABORT, 'Ranks never drop: a lift rank cannot be lowered');
END;

-- ----------------------------------------------------------------------------
-- Statement 09: XP and Rank-Up Trigger (CREATE TRIGGER, unchanged from Checkpoint 2)
-- Explanation: After a set is logged with no XP yet, store its XP, add it to the player's
--              total, and, if the session now meets a higher rank's requirement, award the
--              promotion XP and move the rank up. Re-created here so this script holds
--              every view and trigger the app depends on.
-- ----------------------------------------------------------------------------
DROP TRIGGER IF EXISTS trg_SetLogs_AwardXPAndRankUp;
CREATE TRIGGER trg_SetLogs_AwardXPAndRankUp
AFTER INSERT ON SetLogs
FOR EACH ROW
WHEN NEW.xp_earned = 0
BEGIN
    -- Action 1: store the set's XP = reps x load x multiplier / 20
    UPDATE SetLogs
    SET xp_earned = (
        SELECT CAST(ROUND(NEW.reps_completed
                          * (NEW.weight_lbs + CASE WHEN E.is_bodyweight = 1 THEN P.body_weight_lbs ELSE 0 END)
                          * E.xp_multiplier / 20.0) AS INTEGER)
        FROM Exercises E, WorkoutSessions W
        JOIN Players P ON P.player_id = W.player_id
        WHERE E.exercise_id = NEW.exercise_id
          AND W.session_id = NEW.session_id
    )
    WHERE session_id = NEW.session_id AND set_number = NEW.set_number;

    -- Action 2: add the set's XP to the player's profile
    UPDATE Players
    SET total_xp = total_xp + (SELECT xp_earned FROM SetLogs
                               WHERE session_id = NEW.session_id AND set_number = NEW.set_number)
    WHERE player_id = (SELECT player_id FROM WorkoutSessions WHERE session_id = NEW.session_id);

    -- Action 3: award promotion XP if this session qualifies for a higher rank on the lift
    UPDATE Players
    SET total_xp = total_xp + (
        SELECT promotion_xp FROM Ranks
        WHERE rank_order = (
            SELECT MAX(R.rank_order)
            FROM RankRequirements RR
            JOIN Ranks R ON R.rank_id = RR.rank_id
            WHERE RR.exercise_id = NEW.exercise_id
              AND (SELECT COUNT(*) FROM SetLogs S
                   WHERE S.session_id = NEW.session_id
                     AND S.exercise_id = NEW.exercise_id
                     AND S.reps_completed >= RR.required_reps
                     AND S.weight_lbs >= RR.weight_bw_ratio * Players.body_weight_lbs) >= RR.required_sets))
    WHERE player_id = (SELECT player_id FROM WorkoutSessions WHERE session_id = NEW.session_id)
      AND (SELECT MAX(R.rank_order)
           FROM RankRequirements RR
           JOIN Ranks R ON R.rank_id = RR.rank_id
           WHERE RR.exercise_id = NEW.exercise_id
             AND (SELECT COUNT(*) FROM SetLogs S
                  WHERE S.session_id = NEW.session_id
                    AND S.exercise_id = NEW.exercise_id
                    AND S.reps_completed >= RR.required_reps
                    AND S.weight_lbs >= RR.weight_bw_ratio * Players.body_weight_lbs) >= RR.required_sets)
          > (SELECT R.rank_order FROM PlayerLiftRanks PLR
             JOIN Ranks R ON R.rank_id = PLR.rank_id
             WHERE PLR.player_id = Players.player_id AND PLR.exercise_id = NEW.exercise_id);

    -- Action 4: move the player's rank on this lift up to the highest rank the session qualifies for
    UPDATE PlayerLiftRanks
    SET rank_id = (
            SELECT R.rank_id FROM Ranks R
            WHERE R.rank_order = (
                SELECT MAX(R2.rank_order)
                FROM RankRequirements RR
                JOIN Ranks R2 ON R2.rank_id = RR.rank_id
                JOIN Players P ON P.player_id = PlayerLiftRanks.player_id
                WHERE RR.exercise_id = NEW.exercise_id
                  AND (SELECT COUNT(*) FROM SetLogs S
                       WHERE S.session_id = NEW.session_id
                         AND S.exercise_id = NEW.exercise_id
                         AND S.reps_completed >= RR.required_reps
                         AND S.weight_lbs >= RR.weight_bw_ratio * P.body_weight_lbs) >= RR.required_sets)),
        ranked_since = (SELECT started_at FROM WorkoutSessions WHERE session_id = NEW.session_id)
    WHERE player_id = (SELECT player_id FROM WorkoutSessions WHERE session_id = NEW.session_id)
      AND exercise_id = NEW.exercise_id
      AND (SELECT MAX(R2.rank_order)
           FROM RankRequirements RR
           JOIN Ranks R2 ON R2.rank_id = RR.rank_id
           JOIN Players P ON P.player_id = PlayerLiftRanks.player_id
           WHERE RR.exercise_id = NEW.exercise_id
             AND (SELECT COUNT(*) FROM SetLogs S
                  WHERE S.session_id = NEW.session_id
                    AND S.exercise_id = NEW.exercise_id
                    AND S.reps_completed >= RR.required_reps
                    AND S.weight_lbs >= RR.weight_bw_ratio * P.body_weight_lbs) >= RR.required_sets)
          > (SELECT R.rank_order FROM Ranks R WHERE R.rank_id = PlayerLiftRanks.rank_id);
END;

-- ----------------------------------------------------------------------------
-- Statement 10: Coach Goal Trigger (CREATE TRIGGER)
-- Explanation: After a set is logged, mark any of the player's ACTIVE goals on that lift
--              ACHIEVED once the session has enough sets at the goal's weight and reps,
--              as long as the session is on or before the due date.
-- ----------------------------------------------------------------------------
DROP TRIGGER IF EXISTS trg_SetLogs_CheckGoals;
CREATE TRIGGER trg_SetLogs_CheckGoals
AFTER INSERT ON SetLogs
FOR EACH ROW
BEGIN
    UPDATE Goals
    SET status = 'ACHIEVED'
    WHERE status = 'ACTIVE'
      AND exercise_id = NEW.exercise_id
      AND player_id = (SELECT player_id FROM WorkoutSessions WHERE session_id = NEW.session_id)
      AND due_date >= (SELECT date(started_at) FROM WorkoutSessions WHERE session_id = NEW.session_id)
      AND (SELECT COUNT(*) FROM SetLogs S
           WHERE S.session_id = NEW.session_id
             AND S.exercise_id = NEW.exercise_id
             AND S.reps_completed >= Goals.target_reps
             AND S.weight_lbs >= Goals.target_weight_lbs) >= Goals.target_sets;
END;


-- ============================================================================
-- SECTION 2: APPLICATION RETRIEVAL QUERIES (Statements 11 to 27)
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Statement 11: Player Profile (menu 2; db.get_player)
-- Explanation: Sample parameter: player_id = 2 (liftlena).
-- ----------------------------------------------------------------------------
SELECT player_id, username, coach_name, total_xp, profile_level, sessions_logged,
       last_session, activity_status, lifts_silver_or_better, best_tier, best_division
FROM View_PlayerProfile
WHERE player_id = 2;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 12: Rank on Each Lift and the Next Requirement (menu 2; db.lift_progress)
-- Explanation: Sample parameter: player_id = 2.
-- ----------------------------------------------------------------------------
SELECT exercise_name, tier_name, division, next_tier, next_division,
       next_sets, next_reps, next_weight, best_weight, best_reps
FROM View_LiftProgress
WHERE player_id = 2
ORDER BY rank_order DESC, exercise_name;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 13: Closest to a Rank-Up (menu 2; db.closest_rank_ups; CTE + ROW_NUMBER)
-- Explanation: For each lift, the heaviest load the player has done for the next rank's full
--              sets x reps in one session: ROW_NUMBER orders a session's qualifying sets, and
--              the N-th best (N = sets required) is that load. Sample parameter: player_id = 2.
-- ----------------------------------------------------------------------------
WITH Next AS (
    SELECT exercise_id, exercise_name, is_bodyweight, tier_name, division,
           next_tier, next_division, next_sets, next_reps, next_weight, next_promotion_xp
    FROM View_LiftProgress
    WHERE player_id = 2 AND next_tier IS NOT NULL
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
    WHERE W.player_id = 2
      AND (N.is_bodyweight = 1 OR S.reps_completed >= N.next_reps)
),
Best AS (
    SELECT RS.exercise_id, MAX(RS.amount) AS best_amount
    FROM RankedSets RS JOIN Next N ON N.exercise_id = RS.exercise_id
    WHERE RS.nth = N.next_sets
    GROUP BY RS.exercise_id
)
SELECT N.exercise_name,
       CASE WHEN N.next_tier = 'MYTHIC' THEN 'MYTHIC' ELSE N.next_tier || ' ' || N.next_division END AS next_rank,
       COALESCE(B.best_amount, 0) AS best_amount,
       MAX(0, CASE WHEN N.is_bodyweight = 1 THEN N.next_reps ELSE N.next_weight END
              - COALESCE(B.best_amount, 0)) AS gap,
       CASE WHEN N.is_bodyweight = 1 THEN 'reps' ELSE 'lb' END AS unit,
       ROUND(100.0 * COALESCE(B.best_amount, 0)
             / CASE WHEN N.is_bodyweight = 1 THEN N.next_reps ELSE N.next_weight END, 0) AS pct
FROM Next N LEFT JOIN Best B ON B.exercise_id = N.exercise_id
ORDER BY pct DESC, N.exercise_name;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 14: Personal Records (menu 5; db.personal_records; ROW_NUMBER)
-- Explanation: Heaviest set on each lift and when it happened. Sample parameter: player_id = 1.
-- ----------------------------------------------------------------------------
SELECT exercise_name, weight_lbs, reps_completed, started_at
FROM (
    SELECT E.exercise_name, S.weight_lbs, S.reps_completed, W.started_at,
           ROW_NUMBER() OVER (PARTITION BY S.exercise_id
                              ORDER BY S.weight_lbs DESC, S.reps_completed DESC, W.started_at) AS rn
    FROM SetLogs S
    JOIN WorkoutSessions W ON W.session_id = S.session_id
    JOIN Exercises E ON E.exercise_id = S.exercise_id
    WHERE W.player_id = 1
)
WHERE rn = 1
ORDER BY exercise_name;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 15: Filtered Workout History (menu 4; db.session_history)
-- Explanation: The app keeps one SQL text and passes NULL for an empty filter; "? IS NULL OR"
--              then switches that condition off. Sample parameters: player 2, from
--              2026-11-01, no end date, only sessions with Barbell Row (exercise 5), limit 10.
-- ----------------------------------------------------------------------------
SELECT V.session_id, V.started_at, V.duration_minutes, V.set_count, V.total_volume, V.xp_earned
FROM View_SessionSummary V
WHERE V.player_id = 2
  AND ('2026-11-01' IS NULL OR V.started_at >= '2026-11-01')
  AND (NULL IS NULL OR V.started_at < date(NULL, '+1 day'))
  AND (5 IS NULL OR EXISTS (SELECT 1 FROM SetLogs S
                            WHERE S.session_id = V.session_id AND S.exercise_id = 5))
ORDER BY V.started_at DESC
LIMIT 10;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 16: History Totals (menu 4; db.history_totals; Aggregation)
-- Explanation: Totals for the same filters as Statement 15.
-- ----------------------------------------------------------------------------
SELECT COUNT(*) AS sessions, SUM(set_count) AS sets, SUM(total_volume) AS volume,
       SUM(xp_earned) AS xp, ROUND(AVG(duration_minutes), 0) AS avg_minutes
FROM View_SessionSummary V
WHERE V.player_id = 2
  AND V.started_at >= '2026-11-01'
  AND EXISTS (SELECT 1 FROM SetLogs S WHERE S.session_id = V.session_id AND S.exercise_id = 5);

.print ''

-- ----------------------------------------------------------------------------
-- Statement 17: Quests a Player Can Accept (menu 6; db.available_quests; NOT EXISTS)
-- Explanation: Quests that haven't ended that the player hasn't accepted, with how many
--              players are in. Sample parameters: today = '2026-12-07', player_id = 2.
-- ----------------------------------------------------------------------------
SELECT Q.quest_id, Q.title, Q.quest_type, Q.target_value, Q.xp_reward, Q.start_date, Q.end_date,
       (SELECT COUNT(*) FROM QuestProgress QP WHERE QP.quest_id = Q.quest_id) AS taken_by
FROM Quests Q
WHERE Q.end_date >= '2026-12-07'
  AND NOT EXISTS (SELECT 1 FROM QuestProgress QP
                  WHERE QP.quest_id = Q.quest_id AND QP.player_id = 2)
ORDER BY Q.start_date, Q.end_date;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 18: A Player's Quest Progress (menu 6; db.my_quests)
-- Explanation: Accepted quests with progress as a capped percentage: running quests first,
--              then ended ones, then completed. Sample parameters: player_id = 2, today = '2026-12-07'.
-- ----------------------------------------------------------------------------
SELECT title, quest_type, progress, target_value,
       MIN(100, CAST(ROUND(100.0 * progress / target_value) AS INTEGER)) AS pct,
       end_date, completed_at
FROM View_QuestProgress
WHERE player_id = 2
ORDER BY completed_at IS NOT NULL, end_date < '2026-12-07', end_date, title;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 19: Lift Leaderboard (menu 7; db.lift_board)
-- Explanation: Sample parameter: exercise_id = 1 (Barbell Bench Press).
-- ----------------------------------------------------------------------------
SELECT place, username,
       CASE WHEN tier_name = 'MYTHIC' THEN 'MYTHIC' ELSE tier_name || ' ' || division END AS lift_rank,
       best_weight, ranked_since
FROM View_LiftRankBoard
WHERE exercise_id = 1
ORDER BY place, ranked_since, username;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 20: Profile XP Leaderboard (menu 7; db.xp_board; DENSE_RANK)
-- Explanation: Every player ranked by total XP. No user parameters.
-- ----------------------------------------------------------------------------
SELECT DENSE_RANK() OVER (ORDER BY total_xp DESC) AS place,
       username, total_xp, profile_level
FROM View_PlayerProfile
ORDER BY place, username;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 21: Volume Leaderboard (menu 7; db.volume_board; GROUP BY + HAVING)
-- Explanation: Weight moved since a date the app computes from the user's choice of days.
--              Sample parameter: since = '2026-11-30' (7 days before 2026-12-07).
-- ----------------------------------------------------------------------------
SELECT P.username,
       COUNT(DISTINCT W.session_id) AS sessions,
       SUM(S.reps_completed * S.weight_lbs) AS volume,
       SUM(S.xp_earned) AS xp
FROM Players P
JOIN WorkoutSessions W ON W.player_id = P.player_id
JOIN SetLogs S ON S.session_id = W.session_id
WHERE W.started_at >= '2026-11-30'
GROUP BY P.player_id
HAVING SUM(S.reps_completed) > 0
ORDER BY volume DESC;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 22: Coach Roster (menu 11; db.coach_roster)
-- Explanation: The coach's players with workouts awaiting feedback in the last 14 days,
--              active goals and average rating. Sample parameter: coach_id = 1 (Ana Ruiz).
-- ----------------------------------------------------------------------------
SELECT V.username, V.profile_level, V.sessions_logged, V.last_session, V.activity_status,
       (SELECT COUNT(*) FROM WorkoutSessions W
        WHERE W.player_id = V.player_id AND W.coach_comment IS NULL
          AND W.started_at >= date('now', 'localtime', '-14 days')) AS to_review,
       (SELECT COUNT(*) FROM Goals G WHERE G.player_id = V.player_id AND G.status = 'ACTIVE') AS active_goals,
       (SELECT ROUND(AVG(W.coach_rating), 1) FROM WorkoutSessions W
        WHERE W.player_id = V.player_id AND W.coach_rating IS NOT NULL) AS avg_rating
FROM View_PlayerProfile V
WHERE V.coach_id = 1
ORDER BY V.username;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 23: Weekly Volume with Change (menu 15; db.weekly_volume; CTE + LAG)
-- Explanation: Each player's volume per week (weeks start Monday) and the change from the
--              week before. Sample parameters: coach_id = 1, since = '2026-11-09' (4 weeks).
-- ----------------------------------------------------------------------------
WITH Weekly AS (
    SELECT P.player_id, P.username,
           date(W.started_at, 'weekday 0', '-6 days') AS week_of,
           COUNT(DISTINCT W.session_id) AS sessions,
           SUM(S.reps_completed * S.weight_lbs) AS volume
    FROM Players P
    JOIN WorkoutSessions W ON W.player_id = P.player_id
    JOIN SetLogs S ON S.session_id = W.session_id
    WHERE P.coach_id = 1 AND W.started_at >= '2026-11-09'
    GROUP BY P.player_id, week_of
)
SELECT username, week_of, sessions, volume,
       volume - LAG(volume) OVER (PARTITION BY player_id ORDER BY week_of) AS change
FROM Weekly
ORDER BY username, week_of;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 24: Inactive Players (menu 15; db.inactive_players; NOT EXISTS)
-- Explanation: The coach's players with no workout since a cutoff. Sample parameters:
--              today = '2026-12-07', coach_id = 1, cutoff = '2026-11-23' (14 days).
-- ----------------------------------------------------------------------------
SELECT P.username, V.last_session, V.sessions_logged,
       CAST(julianday('2026-12-07') - julianday(V.last_session) AS INTEGER) AS days_since
FROM Players P JOIN View_PlayerProfile V ON V.player_id = P.player_id
WHERE P.coach_id = 1
  AND NOT EXISTS (SELECT 1 FROM WorkoutSessions W
                  WHERE W.player_id = P.player_id AND W.started_at >= '2026-11-23')
ORDER BY V.last_session;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 25: Rank Distribution by Lift (menu 15; db.rank_distribution; CASE Pivot)
-- Explanation: How many of the coach's players sit in each tier on each lift.
--              Sample parameter: coach_id = 2 (Marcus Lee).
-- ----------------------------------------------------------------------------
SELECT E.exercise_name,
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
WHERE P.coach_id = 2
GROUP BY E.exercise_id
ORDER BY E.exercise_id;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 26: Rank Ladder for One Lift (menu 16; db.ladder)
-- Explanation: What each rank needs on a lift and how many players hold it.
--              Sample parameter: exercise_id = 6 (Pull-Up, a bodyweight ladder by reps).
-- ----------------------------------------------------------------------------
SELECT CASE WHEN R.tier_name = 'MYTHIC' THEN 'MYTHIC' ELSE R.tier_name || ' ' || R.division END AS lift_rank,
       RR.weight_bw_ratio, RR.required_reps, RR.required_sets, R.promotion_xp,
       (SELECT COUNT(*) FROM PlayerLiftRanks PLR
        WHERE PLR.exercise_id = RR.exercise_id AND PLR.rank_id = R.rank_id) AS players_here
FROM RankRequirements RR JOIN Ranks R ON R.rank_id = RR.rank_id
WHERE RR.exercise_id = 6
ORDER BY R.rank_order;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 27: Quest Overview for Coaches (menu 14; db.quest_overview; LEFT JOIN + GROUP BY)
-- Explanation: Every quest with acceptance and completion counts and whether it is running.
--              Sample parameter: today = '2026-12-07'.
-- ----------------------------------------------------------------------------
SELECT Q.quest_id, Q.title, Q.start_date, Q.end_date,
       COUNT(QP.player_id) AS accepted, COUNT(QP.completed_at) AS completed,
       CASE WHEN Q.end_date < '2026-12-07' THEN 'Ended'
            WHEN Q.start_date > '2026-12-07' THEN 'Upcoming' ELSE 'Running' END AS state
FROM Quests Q LEFT JOIN QuestProgress QP ON QP.quest_id = Q.quest_id
GROUP BY Q.quest_id
ORDER BY Q.end_date DESC, Q.title;

.print ''


-- ============================================================================
-- SECTION 3: APPLICATION MODIFICATIONS, DEMO SCENARIO (Statements 28 to 49)
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Statement 28: Create a Player Account (menu 1; db.create_player; fires trg_Players_StartAtIron)
-- Explanation: Sample parameters: username 'rookie_rae', email 'rae@example.com', 150 lb.
--              The trigger gives the new player (id 13) Iron 1 on all 8 lifts.
-- ----------------------------------------------------------------------------
INSERT INTO Players (player_id, username, email, join_date, body_weight_lbs, coach_id)
VALUES (13, 'rookie_rae', 'rae@example.com', '2026-12-07', 150.0, NULL);

-- ----------------------------------------------------------------------------
-- Statement 29: Verify the New Player's Starting Ranks
-- Explanation: Expect 8 rows, all IRON 1.
-- ----------------------------------------------------------------------------
SELECT E.exercise_name, R.tier_name, R.division, PLR.ranked_since
FROM PlayerLiftRanks PLR
JOIN Exercises E ON E.exercise_id = PLR.exercise_id
JOIN Ranks R ON R.rank_id = PLR.rank_id
WHERE PLR.player_id = 13
ORDER BY E.exercise_id;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 30: Coach Creates a Quest (menu 14; db.create_quest)
-- Explanation: Demo step 1: Coach Ana creates "Finals Week Kickoff": log 1 session between
--              2026-12-07 and 2026-12-13 for 250 XP. It becomes quest 11.
-- ----------------------------------------------------------------------------
INSERT INTO Quests (quest_id, title, quest_type, target_value, xp_reward, start_date, end_date)
VALUES (11, 'Finals Week Kickoff', 'SESSION_COUNT', 1, 250, '2026-12-07', '2026-12-13');

-- ----------------------------------------------------------------------------
-- Statement 31: Player Accepts the Quest (menu 6; db.accept_quest)
-- Explanation: Demo step 2: liftlena (player 2) accepts quest 11. Progress counts from now.
-- ----------------------------------------------------------------------------
INSERT INTO QuestProgress (player_id, quest_id, accepted_at)
VALUES (2, 11, '2026-12-07 18:00:00');

-- ----------------------------------------------------------------------------
-- Statement 32: Start the Workout (menu 3; db.log_workout, first INSERT)
-- Explanation: Demo step 3: open session 219 for liftlena. Before this workout she has
--              14,672 XP (level 15), Barbell Row at Bronze 2 (Bronze 3 needs
--              3 x 5 at 92 lb), and an ACTIVE coach goal of bench 3 x 5 at 100 lb.
-- ----------------------------------------------------------------------------
INSERT INTO WorkoutSessions (session_id, player_id, started_at, duration_minutes, notes)
VALUES (219, 2, '2026-12-07 18:30:00', 50, 'Finals week, felt strong');

-- ----------------------------------------------------------------------------
-- Statement 33: Log Six Sets (menu 3; fires both SetLogs triggers per row)
-- Explanation: Bench 3 x 5 at 100 lb and row 3 x 5 at 95 lb. The XP trigger stores each
--              set's XP and, on the third row set, promotes Barbell Row to Bronze 3 (+300 XP).
--              The goal trigger marks the bench goal ACHIEVED on the third bench set.
-- ----------------------------------------------------------------------------
INSERT INTO SetLogs (session_id, set_number, exercise_id, reps_completed, weight_lbs)
VALUES (219, 1, 1, 5, 100),
       (219, 2, 1, 5, 100),
       (219, 3, 1, 5, 100),
       (219, 4, 5, 5, 95),
       (219, 5, 5, 5, 95),
       (219, 6, 5, 5, 95);

-- ----------------------------------------------------------------------------
-- Statement 34: Complete Quests Reached by This Workout (UPDATE with a View Subquery)
-- Explanation: db.complete_quests: mark the player's open quests whose progress now meets
--              the target, when the workout falls inside the quest's dates. Quest 11 qualifies.
-- ----------------------------------------------------------------------------
UPDATE QuestProgress
SET completed_at = MAX('2026-12-07 18:30:00', accepted_at)
WHERE player_id = 2
  AND completed_at IS NULL
  AND quest_id IN (SELECT quest_id FROM View_QuestProgress
                   WHERE player_id = 2 AND completed_at IS NULL
                     AND '2026-12-07 18:30:00' BETWEEN start_date AND end_date || ' 23:59:59'
                     AND progress >= target_value);

-- ----------------------------------------------------------------------------
-- Statement 35: Pay the Quest Reward (UPDATE)
-- Explanation: Add the XP of every quest completed by this workout to the player's total.
-- ----------------------------------------------------------------------------
UPDATE Players
SET total_xp = total_xp + (SELECT COALESCE(SUM(Q.xp_reward), 0)
                           FROM QuestProgress QP JOIN Quests Q ON Q.quest_id = QP.quest_id
                           WHERE QP.player_id = 2 AND QP.completed_at = '2026-12-07 18:30:00')
WHERE player_id = 2;

-- ----------------------------------------------------------------------------
-- Statement 36: Verify the Workout's Effects
-- Explanation: Expect 15,426 XP (level 16), Barbell Row at Bronze 3 since the
--              workout, the bench goal ACHIEVED, quest 11 completed, and 204 XP across the six sets
--              (754 XP in all: 204 from sets + 300 promotion + 250 quest).
-- ----------------------------------------------------------------------------
SELECT P.username, P.total_xp, P.total_xp / 1000 + 1 AS profile_level,
       (SELECT R.tier_name || ' ' || R.division FROM PlayerLiftRanks PLR JOIN Ranks R ON R.rank_id = PLR.rank_id
        WHERE PLR.player_id = 2 AND PLR.exercise_id = 5) AS barbell_row_rank,
       (SELECT status FROM Goals WHERE player_id = 2 AND exercise_id = 1 AND target_weight_lbs = 100) AS bench_goal,
       (SELECT completed_at FROM QuestProgress WHERE player_id = 2 AND quest_id = 11) AS quest_completed,
       (SELECT group_concat(xp_earned, ', ') FROM SetLogs WHERE session_id = 219) AS xp_per_set
FROM Players P
WHERE P.player_id = 2;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 37: Coach Leaves Feedback (menu 12; db.give_feedback)
-- Explanation: Coach Ana rates liftlena's new workout. The subquery only matches sessions
--              from the coach's own players. Sample parameters: comment, rating 5,
--              session 219, coach 1.
-- ----------------------------------------------------------------------------
UPDATE WorkoutSessions
SET coach_comment = 'Bench goal done and row moved up a rank. Hold 100 for one more week.',
    coach_rating = 5
WHERE session_id = 219
  AND player_id IN (SELECT player_id FROM Players WHERE coach_id = 1);

-- ----------------------------------------------------------------------------
-- Statement 38: Coach Claims a Player (menu 11; db.claim_player)
-- Explanation: Coach Ana adds squatsam (player 4), who has no coach, to her roster.
-- ----------------------------------------------------------------------------
UPDATE Players
SET coach_id = 1
WHERE player_id = 4 AND coach_id IS NULL;

-- ----------------------------------------------------------------------------
-- Statement 39: Coach Sends a Goal (menu 13; db.send_goal)
-- Explanation: Coach Ana sends squatsam a squat goal: 3 x 5 at 205 lb by 2026-12-20.
-- ----------------------------------------------------------------------------
INSERT INTO Goals (goal_id, coach_id, player_id, exercise_id, target_weight_lbs, target_reps,
                   target_sets, due_date, message)
VALUES (13, 1, 4, 2, 205, 5, 3, '2026-12-20', 'Welcome back. Build to 205 for 3x5.');

-- ----------------------------------------------------------------------------
-- Statement 40: Coach Cancels an Active Goal (menu 13; db.cancel_goal)
-- Explanation: Coach Marcus (coach 2) cancels his stretch deadlift goal for deadlift_dan
--              (goal 11). Only the coach's own ACTIVE goals can be deleted.
-- ----------------------------------------------------------------------------
DELETE FROM Goals
WHERE goal_id = 11 AND coach_id = 2 AND status = 'ACTIVE';

-- ----------------------------------------------------------------------------
-- Statement 41: Player Updates Body Weight (menu 8; db.update_body_weight)
-- Explanation: squatsam now weighs 165 lb; rank requirements scale with it from his next session.
-- ----------------------------------------------------------------------------
UPDATE Players
SET body_weight_lbs = 165.0
WHERE player_id = 4;

-- ----------------------------------------------------------------------------
-- Statement 42: Player Abandons a Quest (menu 6; db.abandon_quest)
-- Explanation: benchbecca (player 5) drops "December Rep Rally" (quest 7). Completed quests
--              can't be abandoned, so the condition requires completed_at IS NULL.
-- ----------------------------------------------------------------------------
DELETE FROM QuestProgress
WHERE player_id = 5 AND quest_id = 7 AND completed_at IS NULL;

-- ----------------------------------------------------------------------------
-- Statement 43: Coach Deletes a Quest Nobody Accepted (menu 14; db.delete_quest; NOT EXISTS)
-- Explanation: Delete "Winter Break Volume" (quest 10). NOT EXISTS keeps quests that
--              players have accepted.
-- ----------------------------------------------------------------------------
DELETE FROM Quests
WHERE quest_id = 10
  AND NOT EXISTS (SELECT 1 FROM QuestProgress QP WHERE QP.quest_id = Quests.quest_id);

-- ----------------------------------------------------------------------------
-- Statement 44: Add an Exercise (menu 17; db.add_exercise; fires trg_Exercises_StartAtIron)
-- Explanation: Add Front Squat (exercise 9). The trigger gives all 13 players Iron 1 on it.
-- ----------------------------------------------------------------------------
INSERT INTO Exercises (exercise_id, exercise_name, movement_type, xp_multiplier, is_bodyweight)
VALUES (9, 'Front Squat', 'COMPOUND', 1.50, 0);

-- ----------------------------------------------------------------------------
-- Statement 45: Generate the New Exercise's Ladder (menu 17; INSERT ... SELECT)
-- Explanation: One statement builds all 18 steps: 3 x 5 at a body-weight ratio that rises
--              evenly from 0.40 at Iron 2 to 2.20 at Mythic.
-- ----------------------------------------------------------------------------
INSERT INTO RankRequirements (exercise_id, rank_id, weight_bw_ratio, required_reps, required_sets)
SELECT 9, R.rank_id, ROUND(0.40 + (2.20 - 0.40) * (R.rank_order - 2) / 17.0, 2), 5, 3
FROM Ranks R
WHERE R.rank_order >= 2;

-- ----------------------------------------------------------------------------
-- Statement 46: Verify the New Exercise
-- Explanation: Expect 18 ladder steps from 0.4 to 2.2 and 13 players at Iron 1.
-- ----------------------------------------------------------------------------
SELECT E.exercise_name,
       (SELECT COUNT(*) FROM RankRequirements RR WHERE RR.exercise_id = E.exercise_id) AS ladder_steps,
       (SELECT MIN(weight_bw_ratio) FROM RankRequirements RR WHERE RR.exercise_id = E.exercise_id) AS first_ratio,
       (SELECT MAX(weight_bw_ratio) FROM RankRequirements RR WHERE RR.exercise_id = E.exercise_id) AS mythic_ratio,
       (SELECT COUNT(*) FROM PlayerLiftRanks PLR WHERE PLR.exercise_id = E.exercise_id AND PLR.rank_id = 1) AS players_at_iron_1
FROM Exercises E
WHERE E.exercise_id = 9;

.print ''

-- ----------------------------------------------------------------------------
-- Statement 47: Expire Overdue Goals (app start-up; db.expire_goals)
-- Explanation: Mark ACTIVE goals whose due date has passed as EXPIRED.
--              Sample parameter: today = '2026-12-07' (no goals are overdue yet, so 0 rows change).
-- ----------------------------------------------------------------------------
UPDATE Goals
SET status = 'EXPIRED'
WHERE status = 'ACTIVE' AND due_date < '2026-12-07';

-- ----------------------------------------------------------------------------
-- Statement 48: Delete a Workout Logged by Mistake (menu 9; db.delete_session)
-- Explanation: Two statements in one transaction: back the workout's XP out of the
--              player's total, then delete the session (its sets cascade). Ranks stay.
--              Sample parameters: player 12 (bulk_brandon), session 218 (his last workout).
-- ----------------------------------------------------------------------------
BEGIN;
UPDATE Players
SET total_xp = MAX(0, total_xp - (SELECT xp_earned FROM View_SessionSummary
                                  WHERE session_id = 218 AND player_id = 12))
WHERE player_id = 12;
DELETE FROM WorkoutSessions
WHERE session_id = 218 AND player_id = 12;
COMMIT;

-- ----------------------------------------------------------------------------
-- Statement 49: Delete a Player Account (menu 10; db.delete_player; ON DELETE CASCADE)
-- Explanation: Delete rookie_rae (player 13). Her lift ranks go with her by cascade;
--              the final query confirms none are left.
-- ----------------------------------------------------------------------------
DELETE FROM Players
WHERE player_id = 13;

SELECT COUNT(*) AS rookie_rows_left FROM PlayerLiftRanks WHERE player_id = 13;

.print ''
