PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, age INTEGER NOT NULL, sex TEXT NOT NULL,
 height_cm REAL NOT NULL, weight_kg REAL NOT NULL, activity_factor REAL NOT NULL, goal TEXT NOT NULL,
 updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS foods (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, kcal_100g REAL NOT NULL,
 protein_100g REAL NOT NULL, carbs_100g REAL NOT NULL, fat_100g REAL NOT NULL,
 category TEXT NOT NULL DEFAULT '其他');
CREATE TABLE IF NOT EXISTS food_logs (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 food_id INTEGER REFERENCES foods(id), log_date TEXT NOT NULL, grams REAL NOT NULL,
 food_name TEXT NOT NULL, kcal REAL NOT NULL, protein REAL NOT NULL, carbs REAL NOT NULL,
 fat REAL NOT NULL, category TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS exercise_logs (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 log_date TEXT NOT NULL, exercise_name TEXT NOT NULL, minutes REAL NOT NULL,
 met REAL NOT NULL, net_kcal REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_food_date ON food_logs(user_id, log_date);
CREATE INDEX IF NOT EXISTS idx_exercise_date ON exercise_logs(user_id, log_date);

-- New v2 tables: no destructive migration of v1 data.
CREATE TABLE IF NOT EXISTS day_context (
 user_id INTEGER NOT NULL REFERENCES users(id), log_date TEXT NOT NULL,
 busy INTEGER NOT NULL DEFAULT 0, eating_out INTEGER NOT NULL DEFAULT 0,
 sleep_hours REAL, note TEXT NOT NULL DEFAULT '',
 updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY (user_id, log_date));
CREATE TABLE IF NOT EXISTS agent_preferences (
 user_id INTEGER PRIMARY KEY REFERENCES users(id),
 proactive_enabled INTEGER NOT NULL DEFAULT 0,
 preferred_reminder_hour INTEGER NOT NULL DEFAULT 20,
 updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS agent_feedback (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 log_date TEXT NOT NULL, reason TEXT NOT NULL,
 response TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);

-- AI estimates record uncertainty bounds and assumptions; old v6 sources retained.
-- food_logs stores the midpoint for existing totals; these are not verified values.
CREATE TABLE IF NOT EXISTS food_ai_estimates (
 food_log_id INTEGER PRIMARY KEY REFERENCES food_logs(id) ON DELETE CASCADE,
 kcal_low REAL NOT NULL, kcal_high REAL NOT NULL,
 serving TEXT NOT NULL, meal TEXT NOT NULL DEFAULT '',
 assumptions TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'gemini_estimate',
 created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- AI exercise records: preserve load/reps/sets, including workouts without duration.
-- NULL calorie ranges mean the energy expenditure cannot be estimated.
CREATE TABLE IF NOT EXISTS exercise_ai_details (
 exercise_log_id INTEGER PRIMARY KEY REFERENCES exercise_logs(id) ON DELETE CASCADE,
 load_kg REAL, reps INTEGER, sets INTEGER,
 kcal_low REAL, kcal_high REAL, assumptions TEXT NOT NULL DEFAULT '',
 intensity TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'gemini_estimate',
 created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Additive v5 info tables. Existing v4 data is preserved.
CREATE TABLE IF NOT EXISTS food_ai_nutrients (
 food_log_id INTEGER PRIMARY KEY REFERENCES food_logs(id) ON DELETE CASCADE,
 estimated_grams REAL, protein_g REAL, carbs_g REAL, fat_g REAL,
 estimate_note TEXT NOT NULL DEFAULT 'Gemini AI 估算；非實測或核實營養標示');
CREATE TABLE IF NOT EXISTS exercise_ai_ranges (
 exercise_log_id INTEGER PRIMARY KEY REFERENCES exercise_logs(id) ON DELETE CASCADE,
 duration_low_minutes REAL, duration_high_minutes REAL,
 met_low REAL, met_high REAL,
 estimate_note TEXT NOT NULL DEFAULT '活動時間及 MET 假設；未涵蓋未提供的休息時間');

-- v7: FatSecret identifiers are storable; never persist FatSecret response nutrition.
CREATE TABLE IF NOT EXISTS food_reference_ids (
 food_log_id INTEGER PRIMARY KEY REFERENCES food_logs(id) ON DELETE CASCADE,
 fatsecret_food_id TEXT NOT NULL, fatsecret_serving_id TEXT
);

-- v8: Offline user-provided catalog provenance, independent of FatSecret.
CREATE TABLE IF NOT EXISTS food_catalog_matches (
 food_log_id INTEGER PRIMARY KEY REFERENCES food_logs(id) ON DELETE CASCADE,
 catalog_id INTEGER NOT NULL, source TEXT NOT NULL, catalog_name TEXT NOT NULL, unit TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS exercise_catalog_matches (
 exercise_log_id INTEGER PRIMARY KEY REFERENCES exercise_logs(id) ON DELETE CASCADE,
 catalog_id INTEGER NOT NULL, source TEXT NOT NULL, met REAL NOT NULL);
