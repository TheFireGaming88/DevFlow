-- Skills the user installed from published repositories (SKL-001, SKL-005, SKL-006,
-- SKL-008). project_id NULL: every project. The files live under <home>/skills.
CREATE TABLE skills (
    id            TEXT PRIMARY KEY,
    project_id    TEXT REFERENCES projects(id) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    repo          TEXT NOT NULL,
    path          TEXT NOT NULL,
    description   TEXT NOT NULL DEFAULT '',
    license       TEXT,
    enabled       INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    version       INTEGER NOT NULL,
    reason        TEXT,
    latest_commit TEXT,
    checked_at    TEXT,
    uses          INTEGER NOT NULL DEFAULT 0,
    last_used_at  TEXT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE UNIQUE INDEX idx_skills_name ON skills(ifnull(project_id, ''), name);

CREATE TABLE skill_versions (
    skill_id     TEXT NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
    version      INTEGER NOT NULL,
    commit_sha   TEXT NOT NULL,
    files_json   TEXT NOT NULL,
    flags_json   TEXT NOT NULL,
    changes_json TEXT NOT NULL,
    fingerprint  TEXT NOT NULL,
    installed_at TEXT NOT NULL,
    PRIMARY KEY (skill_id, version)
);

-- What DevFlow proposed for a task, whatever became of it.
CREATE TABLE skill_proposals (
    id             TEXT PRIMARY KEY,
    task_id        TEXT REFERENCES tasks(id) ON DELETE CASCADE,
    project_id     TEXT REFERENCES projects(id) ON DELETE CASCADE,
    candidate_json TEXT NOT NULL,
    reason         TEXT NOT NULL,
    part           TEXT,
    state          TEXT NOT NULL DEFAULT 'proposed'
                   CHECK (state IN ('proposed', 'installed', 'declined')),
    created_at     TEXT NOT NULL,
    decided_at     TEXT
);
CREATE INDEX idx_skill_proposals_state ON skill_proposals(state, created_at);
