-- Extend link kinds while preserving every row, revision and stable cursor.
DROP VIEW finance_projection_current_links;
ALTER TABLE finance_projection_link_events RENAME TO finance_projection_link_events_21;

-- Explicit analytical evidence. Original resource and ledger records remain in their existing tables.
CREATE TABLE finance_projection_link_events (
    link_id TEXT NOT NULL CHECK(length(link_id)=32),
    revision INTEGER NOT NULL CHECK(revision IN (1,2)),
    state TEXT NOT NULL CHECK(state IN ('CONFIRMED','REVERSED')),
    previous_revision INTEGER,
    kind TEXT NOT NULL CHECK(kind IN ('MANUAL_IMPORT','OWN_TRANSFER','BILL_PAYMENT','BILL_BASIS','REVERSAL','SALARY_PORTABILITY','CROSS_CURRENCY_TRANSFER','EXTERNAL_BALANCE_TRANSFER')),
    left_ref TEXT NOT NULL CHECK(json_valid(left_ref) AND json_type(left_ref)='array'),
    right_ref TEXT CHECK(right_ref IS NULL OR (json_valid(right_ref) AND json_type(right_ref)='array')),
    definition TEXT NOT NULL CHECK(json_valid(definition) AND json_type(definition)='object'),
    confirmation_digest TEXT UNIQUE CHECK(confirmation_digest IS NULL OR length(confirmation_digest)=64),
    recorded_at TEXT NOT NULL,
    actor TEXT NOT NULL CHECK(length(actor)>0),
    PRIMARY KEY(link_id,revision),
    FOREIGN KEY(link_id,previous_revision) REFERENCES finance_projection_link_events(link_id,revision),
    CHECK((revision=1 AND state='CONFIRMED' AND previous_revision IS NULL AND confirmation_digest IS NOT NULL)
       OR (revision=2 AND state='REVERSED' AND previous_revision=1 AND confirmation_digest IS NULL)),
    CHECK((kind IN ('BILL_BASIS','EXTERNAL_BALANCE_TRANSFER') AND right_ref IS NULL)
       OR (kind NOT IN ('BILL_BASIS','EXTERNAL_BALANCE_TRANSFER') AND right_ref IS NOT NULL))
);

INSERT INTO finance_projection_link_events
(rowid,link_id,revision,state,previous_revision,kind,left_ref,right_ref,definition,confirmation_digest,recorded_at,actor)
SELECT rowid,link_id,revision,state,previous_revision,kind,left_ref,right_ref,definition,confirmation_digest,recorded_at,actor
FROM finance_projection_link_events_21 ORDER BY rowid;
DROP TABLE finance_projection_link_events_21;

CREATE INDEX finance_projection_link_left ON finance_projection_link_events(left_ref,link_id,revision);
CREATE INDEX finance_projection_link_right ON finance_projection_link_events(right_ref,link_id,revision) WHERE right_ref IS NOT NULL;

CREATE VIEW finance_projection_current_links AS
SELECT e.* FROM finance_projection_link_events e
WHERE e.state='CONFIRMED' AND NOT EXISTS (
    SELECT 1 FROM finance_projection_link_events later
    WHERE later.link_id=e.link_id AND later.revision>e.revision
);

CREATE TABLE finance_batch_operations (
    id TEXT PRIMARY KEY CHECK(length(id)=32),
    operation TEXT NOT NULL CHECK(operation IN ('RECONCILIATION','RECONCILIATION_UNDO','RULES','RULES_UNDO')),
    actor TEXT NOT NULL CHECK(length(actor)>0),
    operation_key TEXT NOT NULL,
    request_hash TEXT NOT NULL CHECK(length(request_hash)=64),
    digest TEXT NOT NULL CHECK(length(digest)=64),
    financial_digest TEXT CHECK(financial_digest IS NULL OR length(financial_digest)=64),
    result_json TEXT NOT NULL CHECK(json_valid(result_json)),
    recorded_at TEXT NOT NULL,
    UNIQUE(actor,operation,operation_key)
);

CREATE TABLE finance_batch_items (
    batch_id TEXT NOT NULL REFERENCES finance_batch_operations(id),
    position INTEGER NOT NULL CHECK(position>=0),
    resource_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision>0),
    event_json TEXT NOT NULL CHECK(json_valid(event_json)),
    PRIMARY KEY(batch_id,position)
);

CREATE TABLE finance_taxonomy_order (
    category_id INTEGER UNIQUE REFERENCES categories(id),
    subcategory_id INTEGER UNIQUE REFERENCES of_finance_subcategories(id),
    position INTEGER NOT NULL CHECK(position>=0),
    CHECK((category_id IS NULL)<>(subcategory_id IS NULL))
);
