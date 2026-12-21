-- Index of a project's files and the names defined in them (CTX-004), so a run's
-- context can point at the files a request is about. Refreshed incrementally from
-- the project folder; nothing here is the source of truth for the files themselves.
CREATE TABLE project_files (
    id           INTEGER PRIMARY KEY,
    project_id   TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    path         TEXT NOT NULL,
    size         INTEGER NOT NULL,
    mtime_ns     INTEGER NOT NULL,
    language     TEXT,
    symbols_json TEXT NOT NULL DEFAULT '[]',
    indexed_at   TEXT NOT NULL,
    UNIQUE (project_id, path)
);

-- Keyword terms of each file (path words and symbol names); rowid = project_files.id.
CREATE VIRTUAL TABLE project_files_fts USING fts5(terms, tokenize = 'porter unicode61');

CREATE TRIGGER project_files_after_delete AFTER DELETE ON project_files BEGIN
    DELETE FROM project_files_fts WHERE rowid = old.id;
END;
