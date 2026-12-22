-- How far Claude goes without asking, per conversation; NULL: [claude_cli] permission_mode.
ALTER TABLE conversations ADD COLUMN permission_mode TEXT;

-- Pictures the tools of a task returned: captures of Roblox Studio or Maya, images it read.
-- The bytes live under the DevFlow home (images/<task>/<image>.<ext>); stored_path is
-- relative to that folder. The same picture is kept once per task.
CREATE TABLE task_images (
    id          TEXT PRIMARY KEY,
    task_id     TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    media_type  TEXT NOT NULL,
    size_bytes  INTEGER NOT NULL,
    sha256      TEXT NOT NULL,
    stored_path TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    removed_at  TEXT,
    UNIQUE (task_id, sha256)
);
