-- Searchable task summaries (CHAT-009): each finished task's title, request and the
-- summary it reported, kept in step with task_outcomes by the outcomes repository.
CREATE VIRTUAL TABLE task_outcomes_fts USING fts5(task_id UNINDEXED, text);

INSERT INTO task_outcomes_fts(task_id, text)
SELECT o.task_id, t.title || char(10) || t.request_text || char(10) || o.summary
FROM task_outcomes o JOIN tasks t ON t.id = o.task_id;
