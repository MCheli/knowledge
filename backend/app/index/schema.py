"""SQLite schema for the vault index. The index is disposable: it is rebuilt from the files."""

from __future__ import annotations

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE notes (
    path TEXT PRIMARY KEY,
    basename TEXT NOT NULL,
    folder TEXT NOT NULL,
    title TEXT NOT NULL,
    heading TEXT,
    type TEXT NOT NULL,
    status TEXT,
    updated TEXT,
    date TEXT,
    year INTEGER,
    is_diary_day INTEGER NOT NULL DEFAULT 0,
    is_underscore INTEGER NOT NULL DEFAULT 0,
    maps TEXT NOT NULL DEFAULT '[]',
    tags TEXT NOT NULL DEFAULT '[]',
    aliases TEXT NOT NULL DEFAULT '[]',
    properties TEXT NOT NULL DEFAULT '{}',
    summary TEXT NOT NULL DEFAULT '',
    summary_short TEXT NOT NULL DEFAULT '',
    word_count INTEGER NOT NULL DEFAULT 0,
    mtime REAL NOT NULL,
    size INTEGER NOT NULL,
    front_matter_error TEXT
);
CREATE INDEX notes_type ON notes(type);
CREATE INDEX notes_folder ON notes(folder);
CREATE INDEX notes_date ON notes(date);
CREATE INDEX notes_updated ON notes(updated);
CREATE INDEX notes_status ON notes(status);
CREATE INDEX notes_diary ON notes(is_diary_day, date);

-- One row per (note, map). via = 'category' for membership through front matter,
-- 'self' for the map note itself (so a grant on a map reveals the map page too).
-- `map` is the resolved map title (see app.vault.maps): a note saying "People" is stored under
-- "People Hub" when that is the map note's title. `key` is its comparison form.
CREATE TABLE note_maps (
    path TEXT NOT NULL REFERENCES notes(path) ON DELETE CASCADE,
    map TEXT NOT NULL,
    key TEXT NOT NULL,
    via TEXT NOT NULL,
    PRIMARY KEY (path, key)
);
CREATE INDEX note_maps_map ON note_maps(map);
CREATE INDEX note_maps_key ON note_maps(key);

-- Every name a map note answers to (file name, title, heading, aliases, each with and without
-- a trailing " Hub"), normalised, so configured names resolve inside SQL.
CREATE TABLE map_names (
    key TEXT PRIMARY KEY,
    path TEXT NOT NULL REFERENCES notes(path) ON DELETE CASCADE,
    title TEXT NOT NULL,
    title_key TEXT NOT NULL
);

CREATE TABLE note_tags (
    path TEXT NOT NULL REFERENCES notes(path) ON DELETE CASCADE,
    tag TEXT NOT NULL,
    PRIMARY KEY (path, tag)
);
CREATE INDEX note_tags_tag ON note_tags(tag);

CREATE TABLE links (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL REFERENCES notes(path) ON DELETE CASCADE,
    target TEXT,
    target_raw TEXT NOT NULL,
    alias TEXT,
    kind TEXT NOT NULL,
    line INTEGER NOT NULL,
    section TEXT,
    context TEXT NOT NULL DEFAULT ''
);
CREATE INDEX links_source ON links(source);
CREATE INDEX links_target ON links(target);
CREATE INDEX links_target_source ON links(target, source);

CREATE TABLE observations (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL REFERENCES notes(path) ON DELETE CASCADE,
    category TEXT NOT NULL,
    text TEXT NOT NULL,
    position INTEGER NOT NULL
);
CREATE INDEX observations_path ON observations(path);

CREATE TABLE bases (
    path TEXT NOT NULL REFERENCES notes(path) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    kind TEXT NOT NULL,
    map_name TEXT,
    spec TEXT NOT NULL,
    PRIMARY KEY (path, position)
);

CREATE VIRTUAL TABLE notes_fts USING fts5(
    path UNINDEXED,
    title,
    aliases,
    body,
    tokenize = 'unicode61 remove_diacritics 2'
);
"""
