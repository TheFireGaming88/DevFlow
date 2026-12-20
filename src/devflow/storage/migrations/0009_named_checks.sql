-- Several named checks per project (for example StyLua and selene), each an argv
-- list with its own timeout: [{"name", "command", "timeout_seconds"}]. The single
-- check from 0006 moves over as "check"; its old columns are no longer read.
ALTER TABLE projects ADD COLUMN checks_json TEXT;
UPDATE projects
SET checks_json = json_array(
    json_object(
        'name', 'check',
        'command', json(check_command_json),
        'timeout_seconds', check_timeout_seconds
    )
)
WHERE check_command_json IS NOT NULL;
UPDATE projects SET check_command_json = NULL;
