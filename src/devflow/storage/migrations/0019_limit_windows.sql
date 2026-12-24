-- How many five-hour usage windows a request of this conversation may use before it stops
-- (1: it stops at the limit); NULL: [claude_cli] limit_windows.
ALTER TABLE conversations ADD COLUMN limit_windows INTEGER;
