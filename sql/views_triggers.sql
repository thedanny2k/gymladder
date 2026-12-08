-- ============================================================================
-- GymLadder: views and triggers (Checkpoint 3)
--
-- The game rules live in the database, not in the application:
--   * trg_Players_StartAtIron / trg_Exercises_StartAtIron
--       every player starts at Iron 1 on every lift, including lifts added later
--   * trg_SetLogs_AwardXPAndRankUp   (from Checkpoint 2)
--       each logged set earns XP; a session that meets a higher rank's
--       requirement promotes the lift and awards that rank's promotion XP
--   * trg_SetLogs_CheckGoals
--       a session that meets an active coach goal marks it ACHIEVED
--   * trg_PlayerLiftRanks_NoDemotion
--       ranks never drop
--
-- The views give the application one place to read each summary from.
-- Run after schema.sql and indexes.sql.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- View_PlayerProfile: one row per player with coach, level, activity and best rank
-- (Checkpoint 2 view; "Active" now means a session in the last 14 days)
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
-- View_LiftProgress: each player's rank on each lift, their best set, and what
-- the next rank needs (weight rounded up to a whole pound)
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
-- View_LiftRankBoard: per-lift leaderboard position (DENSE_RANK window function)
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
-- View_SessionSummary: one row per workout with its totals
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
-- View_QuestProgress: every accepted quest with the player's progress.
-- Progress counts from when the player accepted (or the quest started, if later)
-- until the end of the quest's last day.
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
-- trg_Players_StartAtIron: a new player starts at Iron 1 on every lift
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
-- trg_Exercises_StartAtIron: a newly added lift starts at Iron 1 for every player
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
-- trg_PlayerLiftRanks_NoDemotion: a lift's rank can only go up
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
-- trg_SetLogs_AwardXPAndRankUp (Checkpoint 2, Statement 32)
-- After a set is logged with no XP yet, store its XP, add it to the player's
-- total, and, if the session now meets a higher rank's requirement, award the
-- promotion XP and move the rank up.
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
-- trg_SetLogs_CheckGoals: once a session has enough sets at a coach goal's
-- weight and reps (on or before the due date), mark the goal ACHIEVED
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
