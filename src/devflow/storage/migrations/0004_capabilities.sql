-- Capability registry (spec 5.7, SKL-001, SKL-004..SKL-006, SKL-010).
-- One row per capability DevFlow found for a project. Definitions are not stored:
-- only a redacted summary and a fingerprint of the full definition, so a server
-- whose definition changes after approval needs approval again.

CREATE TABLE capabilities (
    id                   TEXT PRIMARY KEY,
    project_id           TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    kind                 TEXT NOT NULL,
    name                 TEXT NOT NULL,
    source               TEXT NOT NULL,
    transport            TEXT NOT NULL,
    summary_json         TEXT NOT NULL,
    fingerprint          TEXT NOT NULL,
    status               TEXT NOT NULL,
    status_reason        TEXT,
    approved_fingerprint TEXT,
    present              INTEGER NOT NULL DEFAULT 1,
    decided_at           TEXT,
    created_at           TEXT NOT NULL,
    updated_at           TEXT NOT NULL,
    UNIQUE (project_id, kind, name)
);
CREATE INDEX idx_capabilities_project ON capabilities(project_id, status);
