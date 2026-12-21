-- Retention (CONV-008): an attachment whose file was removed keeps its row, so the
-- message still says what was attached and when the file went.
ALTER TABLE attachments ADD COLUMN removed_at TEXT;
