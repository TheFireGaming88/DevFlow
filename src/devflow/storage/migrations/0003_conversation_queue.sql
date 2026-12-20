-- Follow-up messages queued behind a conversation's active task (spec CHAT-008).
-- A queued request is a task in state 'received' listed here; it leaves this table
-- when it starts, so it is never shown as running before it actually runs.

CREATE TABLE conversation_queue (
    task_id         TEXT PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    cwd             TEXT,
    enqueued_at     TEXT NOT NULL
);
CREATE INDEX idx_conversation_queue_order ON conversation_queue(conversation_id, enqueued_at);
