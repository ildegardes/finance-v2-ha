-- Activate the additional native patterns only for new observations.
CREATE TABLE of_classification_operational_cutoff (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    after_run INTEGER NOT NULL CHECK(after_run>=0)
);
INSERT INTO of_classification_operational_cutoff
SELECT 1,coalesce(max(sequence),0) FROM of_classification_import_order;
