-- Explicit analytical evidence. Original resource and ledger records remain in their existing tables.
CREATE TABLE finance_projection_link_events (
    link_id TEXT NOT NULL CHECK(length(link_id)=32),
    revision INTEGER NOT NULL CHECK(revision IN (1,2)),
    state TEXT NOT NULL CHECK(state IN ('CONFIRMED','REVERSED')),
    previous_revision INTEGER,
    kind TEXT NOT NULL CHECK(kind IN ('MANUAL_IMPORT','OWN_TRANSFER','BILL_PAYMENT','BILL_BASIS')),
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
    CHECK((kind='BILL_BASIS' AND right_ref IS NULL) OR (kind<>'BILL_BASIS' AND right_ref IS NOT NULL))
);

CREATE INDEX finance_projection_link_left ON finance_projection_link_events(left_ref,link_id,revision);
CREATE INDEX finance_projection_link_right ON finance_projection_link_events(right_ref,link_id,revision) WHERE right_ref IS NOT NULL;

CREATE VIEW finance_projection_current_links AS
SELECT e.* FROM finance_projection_link_events e
WHERE e.state='CONFIRMED' AND NOT EXISTS (
    SELECT 1 FROM finance_projection_link_events later
    WHERE later.link_id=e.link_id AND later.revision>e.revision
);
