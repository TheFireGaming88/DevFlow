-- Files the user attached to a chat message (CHAT-010). The bytes live under the
-- DevFlow home (attachments/<conversation>/<attachment>/<file name>); stored_path is
-- relative to that folder. An attachment is uploaded first (message_id NULL), then
-- bound to the message and task it was sent with.
CREATE TABLE attachments (
    id              TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    message_id      TEXT REFERENCES messages(id) ON DELETE SET NULL,
    task_id         TEXT REFERENCES tasks(id) ON DELETE SET NULL,
    filename        TEXT NOT NULL,
    media_type      TEXT NOT NULL,
    size_bytes      INTEGER NOT NULL,
    sha256          TEXT NOT NULL,
    stored_path     TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE INDEX idx_attachments_conversation ON attachments(conversation_id, created_at);
CREATE INDEX idx_attachments_task ON attachments(task_id);
CREATE INDEX idx_attachments_message ON attachments(message_id);
