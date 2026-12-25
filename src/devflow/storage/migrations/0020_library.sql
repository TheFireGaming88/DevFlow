-- Which task used or saved which item of the library, and what the user thought of a task's
-- answer. How often an item was used and its rating are counted from these, so that several
-- programs can write at once and a changed opinion counts once.
CREATE TABLE library_uses (
    item_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    used_at TEXT NOT NULL,
    PRIMARY KEY (item_id, task_id)
);

CREATE TABLE task_ratings (
    task_id TEXT PRIMARY KEY,
    rating INTEGER NOT NULL CHECK (rating IN (-1, 1)),
    note TEXT NOT NULL DEFAULT '',
    rated_at TEXT NOT NULL
);
