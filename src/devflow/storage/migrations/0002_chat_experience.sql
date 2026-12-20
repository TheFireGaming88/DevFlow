-- Unified Chat and selective learning: durable conversations and messages (spec
-- CONV-001, 10.2A) and experience records with provenance (spec 4.3, 5.8, 10.4).
-- Full-text indexes are standalone FTS5 tables maintained by the repositories.

CREATE TABLE conversations (
    id          TEXT PRIMARY KEY,
    project_id  TEXT REFERENCES projects(id) ON DELETE SET NULL,
    title       TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX idx_conversations_project ON conversations(project_id, updated_at);

CREATE TABLE messages (
    id               TEXT PRIMARY KEY,
    conversation_id  TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role             TEXT NOT NULL,
    content          TEXT NOT NULL,
    task_id          TEXT REFERENCES tasks(id) ON DELETE SET NULL,
    metadata_json    TEXT NOT NULL DEFAULT '{}',
    created_at       TEXT NOT NULL
);
CREATE INDEX idx_messages_conversation ON messages(conversation_id, created_at);
CREATE INDEX idx_messages_task ON messages(task_id);

CREATE VIRTUAL TABLE messages_fts USING fts5(message_id UNINDEXED, content);

CREATE TABLE experience_records (
    id                  TEXT PRIMARY KEY,
    project_id          TEXT REFERENCES projects(id) ON DELETE CASCADE,
    scope               TEXT NOT NULL,
    status              TEXT NOT NULL,
    kind                TEXT NOT NULL,
    statement           TEXT NOT NULL,
    normalized          TEXT NOT NULL,
    evidence_json       TEXT NOT NULL DEFAULT '[]',
    confidence          REAL NOT NULL,
    provenance_json     TEXT NOT NULL DEFAULT '{}',
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL,
    invalidated_reason  TEXT
);
CREATE INDEX idx_experience_status ON experience_records(status, scope, project_id);
CREATE INDEX idx_experience_normalized ON experience_records(normalized);

CREATE VIRTUAL TABLE experience_fts USING fts5(record_id UNINDEXED, statement);
