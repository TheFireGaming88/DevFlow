-- What the user lets a task do with an approved MCP server without asking, and what
-- the server offered when DevFlow last connected to it.
ALTER TABLE capabilities ADD COLUMN tool_policy TEXT NOT NULL DEFAULT 'ask'
    CHECK (tool_policy IN ('ask', 'read', 'all'));
ALTER TABLE capabilities ADD COLUMN probe_json TEXT;
ALTER TABLE capabilities ADD COLUMN probed_at TEXT;
