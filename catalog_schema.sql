-- Database schema only; no third-party nutrition records.
CREATE TABLE food_catalog (id INTEGER PRIMARY KEY, source TEXT NOT NULL, source_row INTEGER NOT NULL, external_id TEXT, name TEXT NOT NULL, aliases TEXT, kcal REAL, protein REAL, fat REAL, carbs REAL, unit TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', UNIQUE(source,source_row));
CREATE INDEX idx_food_name ON food_catalog(name);
CREATE TABLE exercise_catalog (id INTEGER PRIMARY KEY, source TEXT NOT NULL, source_row INTEGER NOT NULL, name TEXT NOT NULL, name_en TEXT, category TEXT, intensity TEXT, met REAL, reference_weight_kg REAL, reference_kcal_hour REAL, note TEXT NOT NULL DEFAULT '', UNIQUE(source,source_row));
CREATE INDEX idx_exercise_name ON exercise_catalog(name);
CREATE TABLE source_meta(source TEXT PRIMARY KEY, filename TEXT NOT NULL, sheet TEXT NOT NULL, description TEXT NOT NULL, license_note TEXT NOT NULL);
CREATE VIRTUAL TABLE food_fts USING fts5(name,aliases,content='food_catalog',content_rowid='id',tokenize='unicode61');
CREATE VIRTUAL TABLE exercise_fts USING fts5(name,name_en,content='exercise_catalog',content_rowid='id',tokenize='unicode61');
