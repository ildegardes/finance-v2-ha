-- Pin the import frontier before enabling revised native rules and ticker extraction.
CREATE TABLE of_classification_policy_cutoff (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    after_run INTEGER NOT NULL CHECK(after_run>=0)
);
INSERT INTO of_classification_policy_cutoff
SELECT 1,coalesce(max(sequence),0) FROM of_classification_import_order;

-- Separate automatic evidence from the owner event chain and its confirmation IDs.
CREATE TABLE of_classification_prospective_events (
    id INTEGER PRIMARY KEY,
    connection_id TEXT NOT NULL,
    resource TEXT NOT NULL DEFAULT 'transactions' CHECK(resource='transactions'),
    account_id TEXT NOT NULL,
    transaction_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    decision_json TEXT NOT NULL CHECK(json_valid(decision_json)),
    UNIQUE(connection_id,account_id,transaction_id,payload_hash),
    FOREIGN KEY(connection_id,resource,account_id,transaction_id)
        REFERENCES of_resource_records(connection_id,resource,parent_id,external_id),
    FOREIGN KEY(run_id,connection_id) REFERENCES of_sync_runs(id,connection_id)
);
