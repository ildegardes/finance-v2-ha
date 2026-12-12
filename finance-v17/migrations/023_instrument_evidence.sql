-- Append-only identity evidence. This table stores no amounts or financial facts.
CREATE TABLE finance_instrument_events (
    event_id INTEGER PRIMARY KEY,
    association_id TEXT NOT NULL CHECK(length(association_id)=32),
    action TEXT NOT NULL CHECK(action IN ('ATTEST','REVOKE')),
    instrument TEXT NOT NULL CHECK(instrument IN ('BANK','CREDIT')),
    local_account_id INTEGER REFERENCES accounts(id),
    local_card_id INTEGER REFERENCES cards(id),
    connection_id TEXT NOT NULL,
    provider_ref TEXT NOT NULL,
    binding_hash TEXT,
    valid_from TEXT NOT NULL CHECK(date(valid_from,'+0 days') IS valid_from),
    valid_to TEXT CHECK(valid_to IS NULL OR (date(valid_to,'+0 days') IS valid_to AND valid_to>=valid_from)),
    evidence TEXT NOT NULL CHECK(length(trim(evidence))>0),
    actor TEXT NOT NULL CHECK(length(actor)>0),
    operation_key TEXT NOT NULL,
    request_digest TEXT NOT NULL CHECK(length(request_digest)=64),
    recorded_at TEXT NOT NULL,
    CHECK((instrument='BANK' AND local_account_id IS NOT NULL AND local_card_id IS NULL)
       OR (instrument='CREDIT' AND local_card_id IS NOT NULL AND local_account_id IS NULL)),
    UNIQUE(association_id,action),
    UNIQUE(actor,operation_key)
);
CREATE INDEX finance_instrument_provider_window
    ON finance_instrument_events(connection_id,provider_ref,valid_from,valid_to,action);
