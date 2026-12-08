PRAGMA foreign_keys = ON;

CREATE TABLE Coaches (
    coach_id INTEGER PRIMARY KEY,
    first_name VARCHAR(50) NOT NULL,
    last_name VARCHAR(50) NOT NULL,
    email VARCHAR(100) NOT NULL UNIQUE,
    certification VARCHAR(100),
    specialty VARCHAR(50)
);

CREATE TABLE Players (
    player_id INTEGER PRIMARY KEY,
    username VARCHAR(30) NOT NULL UNIQUE,
    email VARCHAR(100) NOT NULL UNIQUE,
    join_date DATE NOT NULL DEFAULT CURRENT_DATE,
    body_weight_lbs DECIMAL(5,1) NOT NULL CHECK (body_weight_lbs > 0.0),
    total_xp INTEGER NOT NULL DEFAULT 0 CHECK (total_xp >= 0),
    coach_id INTEGER,
    FOREIGN KEY (coach_id) REFERENCES Coaches(coach_id) ON UPDATE CASCADE ON DELETE SET NULL
);

CREATE TABLE Ranks (
    rank_id INTEGER PRIMARY KEY,
    tier_name VARCHAR(10) NOT NULL CHECK (tier_name IN ('IRON', 'BRONZE', 'SILVER', 'GOLD', 'PLATINUM', 'DIAMOND', 'MYTHIC')),
    division INTEGER NOT NULL CHECK (division BETWEEN 1 AND 3),
    rank_order INTEGER NOT NULL UNIQUE CHECK (rank_order > 0),
    promotion_xp INTEGER NOT NULL DEFAULT 0 CHECK (promotion_xp >= 0),
    UNIQUE (tier_name, division)
);

CREATE TABLE Exercises (
    exercise_id INTEGER PRIMARY KEY,
    exercise_name VARCHAR(100) NOT NULL UNIQUE,
    movement_type VARCHAR(10) NOT NULL CHECK (movement_type IN ('COMPOUND', 'ISOLATION')),
    xp_multiplier DECIMAL(3,2) NOT NULL DEFAULT 1.00 CHECK (xp_multiplier > 0.0),
    is_bodyweight BOOLEAN NOT NULL DEFAULT 0
);

CREATE TABLE Quests (
    quest_id INTEGER PRIMARY KEY,
    title VARCHAR(100) NOT NULL,
    quest_type VARCHAR(15) NOT NULL CHECK (quest_type IN ('TOTAL_VOLUME', 'TOTAL_REPS', 'SESSION_COUNT', 'RANK_UPS')),
    target_value DECIMAL(8,2) NOT NULL CHECK (target_value > 0.0),
    xp_reward INTEGER NOT NULL CHECK (xp_reward > 0),
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    CHECK (end_date >= start_date)
);

CREATE TABLE WorkoutSessions (
    session_id INTEGER PRIMARY KEY,
    player_id INTEGER NOT NULL,
    started_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    duration_minutes INTEGER CHECK (duration_minutes > 0),
    notes TEXT,
    coach_comment TEXT,
    coach_rating INTEGER CHECK (coach_rating BETWEEN 1 AND 5),
    FOREIGN KEY (player_id) REFERENCES Players(player_id) ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE TABLE Goals (
    goal_id INTEGER PRIMARY KEY,
    coach_id INTEGER NOT NULL,
    player_id INTEGER NOT NULL,
    exercise_id INTEGER NOT NULL,
    target_weight_lbs DECIMAL(6,2) NOT NULL CHECK (target_weight_lbs >= 0.0),
    target_reps INTEGER NOT NULL CHECK (target_reps > 0),
    target_sets INTEGER NOT NULL CHECK (target_sets > 0),
    due_date DATE NOT NULL,
    status VARCHAR(10) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'ACHIEVED', 'EXPIRED')),
    message TEXT,
    FOREIGN KEY (coach_id) REFERENCES Coaches(coach_id) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (player_id) REFERENCES Players(player_id) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (exercise_id) REFERENCES Exercises(exercise_id) ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE TABLE RankRequirements (
    exercise_id INTEGER NOT NULL,
    rank_id INTEGER NOT NULL,
    weight_bw_ratio DECIMAL(4,2) NOT NULL CHECK (weight_bw_ratio >= 0.0),
    required_reps INTEGER NOT NULL CHECK (required_reps > 0),
    required_sets INTEGER NOT NULL CHECK (required_sets > 0),
    PRIMARY KEY (exercise_id, rank_id),
    FOREIGN KEY (exercise_id) REFERENCES Exercises(exercise_id) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (rank_id) REFERENCES Ranks(rank_id) ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE TABLE PlayerLiftRanks (
    player_id INTEGER NOT NULL,
    exercise_id INTEGER NOT NULL,
    rank_id INTEGER NOT NULL DEFAULT 1,
    ranked_since DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (player_id, exercise_id),
    FOREIGN KEY (player_id) REFERENCES Players(player_id) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (exercise_id) REFERENCES Exercises(exercise_id) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (rank_id) REFERENCES Ranks(rank_id) ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE TABLE QuestProgress (
    player_id INTEGER NOT NULL,
    quest_id INTEGER NOT NULL,
    accepted_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at DATETIME,
    PRIMARY KEY (player_id, quest_id),
    CHECK (completed_at IS NULL OR completed_at >= accepted_at),
    FOREIGN KEY (player_id) REFERENCES Players(player_id) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (quest_id) REFERENCES Quests(quest_id) ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE TABLE SetLogs (
    session_id INTEGER NOT NULL,
    set_number INTEGER NOT NULL CHECK (set_number > 0),
    exercise_id INTEGER NOT NULL,
    reps_completed INTEGER NOT NULL CHECK (reps_completed > 0),
    weight_lbs DECIMAL(6,2) NOT NULL DEFAULT 0.0 CHECK (weight_lbs >= 0.0),
    xp_earned INTEGER NOT NULL DEFAULT 0 CHECK (xp_earned >= 0),
    PRIMARY KEY (session_id, set_number),
    FOREIGN KEY (session_id) REFERENCES WorkoutSessions(session_id) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (exercise_id) REFERENCES Exercises(exercise_id) ON UPDATE CASCADE ON DELETE RESTRICT
);
