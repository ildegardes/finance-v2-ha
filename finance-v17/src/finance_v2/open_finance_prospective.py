"""Record the classification evidence observed while ingesting a transaction page."""
from decimal import Decimal
import json

from .open_finance_classification import Classifier, Facts, classification_contract, encode


def record_observations(db, config, parent, run_id, stamp, observations):
    classifier = Classifier(db, {config.id})
    if classifier.cutoff is None:
        return
    account = db.execute(
        "SELECT json_extract(payload_json,'$.type') FROM of_resource_records "
        "WHERE connection_id=? AND resource='accounts' AND parent_id='' AND external_id=? AND state='PRESENT'",
        (config.id, parent),
    ).fetchone()
    if not account or account[0] not in {"BANK", "CREDIT"}:
        return
    from .open_finance_analytics import _category

    connector = classifier.scope(config.id)
    for external, raw, payload_hash, sequence in observations:
        if sequence <= classifier.cutoff:
            continue
        identity = (config.id, parent, external)
        data = json.loads(raw, parse_float=Decimal)
        category = _category(data, config.id)['key']
        facts = Facts.from_observation(identity, data, config.institution, account[0],
                                      category, connector, sequence, run_id)
        decision = classifier.classify(facts, category)
        if decision['event'] is not None or decision['origin'] not in {'CUSTOM', 'NATIVE'}:
            continue
        contract = classification_contract(decision, facts)
        if not contract['eligible_event'] or 'rule_id' not in decision:
            continue
        db.execute(
            "INSERT INTO of_classification_prospective_events(connection_id,account_id,transaction_id,run_id,"
            "payload_hash,recorded_at,decision_json) VALUES(?,?,?,?,?,?,?) "
            "ON CONFLICT(connection_id,account_id,transaction_id,payload_hash) DO NOTHING",
            (*identity, run_id, payload_hash, stamp, encode(contract)),
        )
