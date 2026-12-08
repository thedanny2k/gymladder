-- Secondary indexes added in Checkpoint 2 for the joins and filters the queries use most.
CREATE INDEX idx_WorkoutSessions_player_date ON WorkoutSessions(player_id, started_at);
CREATE INDEX idx_SetLogs_exercise ON SetLogs(exercise_id);
CREATE INDEX idx_Players_coach ON Players(coach_id);
CREATE INDEX idx_PlayerLiftRanks_rank ON PlayerLiftRanks(rank_id);
CREATE INDEX idx_Goals_player ON Goals(player_id);
