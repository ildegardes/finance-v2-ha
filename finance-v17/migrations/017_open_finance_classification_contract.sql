-- Add owner-managed subcategories and manual selection batches.
CREATE TABLE of_finance_subcategories (
    id INTEGER PRIMARY KEY,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    name TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
    UNIQUE(category_id,normalized_name)
);

CREATE TABLE of_classification_manual_batches (
    id TEXT PRIMARY KEY,
    preview_digest TEXT NOT NULL UNIQUE CHECK(length(preview_digest)=64),
    request_json TEXT NOT NULL CHECK(json_valid(request_json)),
    applied_count INTEGER NOT NULL CHECK(applied_count>=0),
    recorded_at TEXT NOT NULL,
    actor TEXT NOT NULL
);

ALTER TABLE of_classification_events ADD COLUMN manual_batch_id TEXT
    REFERENCES of_classification_manual_batches(id);
CREATE INDEX of_classification_manual_batch
    ON of_classification_events(manual_batch_id,id) WHERE manual_batch_id IS NOT NULL;
