-- DevFlow core schema: projects, tasks, steps, events, approvals, workflows,
-- execution sessions, and task outcomes. JSON columns hold redacted JSON text.

CREATE TABLE projects (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE,
    root_path    TEXT,
    description  TEXT NOT NULL DEFAULT '',
    instructions TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);

CREATE TABLE tasks (
    id               TEXT PRIMARY KEY,
    project_id       TEXT REFERENCES projects(id) ON DELETE SET NULL,
    conversation_id  TEXT,
    parent_task_id   TEXT REFERENCES tasks(id) ON DELETE SET NULL,
    title            TEXT NOT NULL,
    request_text     TEXT NOT NULL,
    state            TEXT NOT NULL,
    brief_json       TEXT,
    runtime          TEXT,
    requested_model  TEXT,
    requested_effort TEXT,
    error_json       TEXT,
    -- Execution lease: the process running the task renews it; an expired lease on an
    -- active task means the run was interrupted (process crash or restart).
    lease_owner      TEXT,
    lease_expires_at TEXT,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL,
    completed_at     TEXT
);
CREATE INDEX idx_tasks_project ON tasks(project_id, created_at);
CREATE INDEX idx_tasks_state ON tasks(state);
CREATE INDEX idx_tasks_conversation ON tasks(conversation_id, created_at);

CREATE TABLE task_steps (
    id          TEXT PRIMARY KEY,
    task_id     TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    step_key    TEXT NOT NULL,
    step_type   TEXT NOT NULL,
    state       TEXT NOT NULL,
    attempt     INTEGER NOT NULL DEFAULT 1,
    output_json TEXT,
    error_json  TEXT,
    started_at  TEXT,
    finished_at TEXT,
    UNIQUE (task_id, step_key)
);

CREATE TABLE events (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id      TEXT REFERENCES tasks(id) ON DELETE CASCADE,
    session_id   TEXT,
    kind         TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at   TEXT NOT NULL
);
CREATE INDEX idx_events_task ON events(task_id, id);

CREATE TABLE approvals (
    id                   TEXT PRIMARY KEY,
    task_id              TEXT REFERENCES tasks(id) ON DELETE CASCADE,
    session_id           TEXT,
    category             TEXT NOT NULL,
    target               TEXT NOT NULL,
    description          TEXT NOT NULL,
    consequences         TEXT NOT NULL DEFAULT '',
    resolution_hint_json TEXT NOT NULL DEFAULT '{}',
    state                TEXT NOT NULL,
    requested_at         TEXT NOT NULL,
    decided_at           TEXT,
    decided_by           TEXT,
    channel              TEXT,
    decision_note        TEXT
);
CREATE INDEX idx_approvals_state ON approvals(state, requested_at);
CREATE INDEX idx_approvals_task ON approvals(task_id);

CREATE TABLE workflows (
    id          TEXT PRIMARY KEY,
    domain      TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE TABLE workflow_versions (
    id              TEXT PRIMARY KEY,
    workflow_id     TEXT NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    version         INTEGER NOT NULL,
    definition_json TEXT NOT NULL,
    status          TEXT NOT NULL,
    provenance_json TEXT NOT NULL DEFAULT '{}',
    created_at      TEXT NOT NULL,
    UNIQUE (workflow_id, version)
);

CREATE TABLE execution_sessions (
    id                  TEXT PRIMARY KEY,
    task_id             TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    runtime             TEXT NOT NULL,
    model               TEXT,
    effort              TEXT,
    effective_model     TEXT,
    external_handle     TEXT,
    external_url        TEXT,
    state               TEXT NOT NULL,
    learning_state      TEXT NOT NULL,
    cleanup_state       TEXT NOT NULL,
    cleanup_report_json TEXT,
    metadata_json       TEXT NOT NULL DEFAULT '{}',
    started_at          TEXT NOT NULL,
    ended_at            TEXT
);
CREATE INDEX idx_sessions_task ON execution_sessions(task_id, started_at);

CREATE TABLE task_outcomes (
    task_id             TEXT PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
    summary             TEXT NOT NULL,
    validation_json     TEXT NOT NULL,
    changed_files_json  TEXT NOT NULL DEFAULT '[]',
    artifacts_json      TEXT NOT NULL DEFAULT '[]',
    decisions_json      TEXT NOT NULL DEFAULT '[]',
    open_issues_json    TEXT NOT NULL DEFAULT '[]',
    metrics_json        TEXT NOT NULL DEFAULT '{}',
    created_at          TEXT NOT NULL
);
