-- A project's own check command (spec 5.9 QLT, WFE-006): an argv list DevFlow runs
-- itself, without a shell, in the project folder after the work. Set only by the
-- user (`devflow project set-check`), never by a runtime.
ALTER TABLE projects ADD COLUMN check_command_json TEXT;
ALTER TABLE projects ADD COLUMN check_timeout_seconds INTEGER NOT NULL DEFAULT 600;
