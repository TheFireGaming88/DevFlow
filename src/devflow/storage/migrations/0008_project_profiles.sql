-- What DevFlow found in a project's files (spec 6.4): kinds, conventions, the tools
-- it uses and whether this host has them, suggested checks. JSON, refreshed by
-- `devflow project inspect`; NULL until the project is inspected.
ALTER TABLE projects ADD COLUMN profile_json TEXT;
