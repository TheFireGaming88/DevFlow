-- Research bundles and their sources (spec 5.3: RES-001..RES-005, RES-009).
-- A bundle is what one research call returned for a task, after DevFlow checked it.
-- Sources keep what the runtime cited and what DevFlow observed: whether the URL was
-- fetched in that run (with the HTTP status) or only appeared in search results.

CREATE TABLE research_bundles (
    id                  TEXT PRIMARY KEY,
    task_id             TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    project_id          TEXT REFERENCES projects(id) ON DELETE SET NULL,
    session_id          TEXT,
    question            TEXT NOT NULL,
    summary             TEXT NOT NULL,
    findings_json       TEXT NOT NULL,
    version_notes_json  TEXT NOT NULL,
    open_questions_json TEXT NOT NULL,
    warnings_json       TEXT NOT NULL,
    runtime             TEXT NOT NULL,
    model               TEXT,
    created_at          TEXT NOT NULL
);
CREATE INDEX idx_research_bundles_task ON research_bundles(task_id, created_at);

CREATE TABLE research_sources (
    id                TEXT PRIMARY KEY,
    bundle_id         TEXT NOT NULL REFERENCES research_bundles(id) ON DELETE CASCADE,
    project_id        TEXT REFERENCES projects(id) ON DELETE SET NULL,
    position          INTEGER NOT NULL,
    url               TEXT NOT NULL,
    title             TEXT NOT NULL,
    kind              TEXT NOT NULL,
    excerpt           TEXT NOT NULL,
    fetched           INTEGER NOT NULL,
    http_status       INTEGER,
    in_search_results INTEGER NOT NULL,
    retrieved_at      TEXT,
    created_at        TEXT NOT NULL
);
CREATE INDEX idx_research_sources_bundle ON research_sources(bundle_id, position);
CREATE INDEX idx_research_sources_project_url ON research_sources(project_id, url);
