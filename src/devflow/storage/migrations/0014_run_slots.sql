-- ORC-007: while a task runs it holds a run slot, with the work tree it runs in.
-- A slot counts only while the task's lease is live, so a crashed run frees it.
ALTER TABLE tasks ADD COLUMN slot_workspace TEXT;
ALTER TABLE tasks ADD COLUMN slot_at TEXT;
CREATE INDEX idx_tasks_slot ON tasks(slot_at) WHERE slot_at IS NOT NULL;
