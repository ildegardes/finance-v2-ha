CREATE TABLE finance_asset_batches (
    batch_id TEXT PRIMARY KEY,
    actor TEXT NOT NULL,
    operation_key TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    proposal TEXT NOT NULL,
    UNIQUE(actor,operation_key)
);
CREATE TABLE finance_asset_events (
    asset_key TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision>0),
    batch_id TEXT NOT NULL REFERENCES finance_asset_batches(batch_id),
    override_class TEXT,
    PRIMARY KEY(asset_key,revision)
);
