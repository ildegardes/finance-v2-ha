"""Correct one recurring expense while preserving its occurrence and invoice ledgers."""
import json

from ..idempotency import canonical_payload_hash
from .clock import utc_text
from .errors import Conflict, ValidationError
from .idempotent import execute_financial
from .invoices import effective_total, move_card_expense, paid_cents
from .recurrence import create_occurrence_override, remove_occurrence_override
from .support import audit_event, require_row


def _invoice(db, invoice_id):
    row = require_row(db,"SELECT * FROM invoices WHERE id=?",(invoice_id,),"invoice")
    paid = paid_cents(db,invoice_id)
    if row["state"] not in ("OPEN","CLOSED") or paid:
        raise Conflict("paid or terminal invoice prevents occurrence correction")
    return {"id":invoice_id,"due_date":row["due_date"],"state":row["state"],
            "card_id":row["card_id"],"total_cents":effective_total(db,invoice_id)}


def preview(db, expense_id, new_due_date=None, reverse_event=None):
    if (new_due_date is None)==(reverse_event is None):
        raise ValidationError("provide the new due date or one correction event for reversal")
    expense = dict(require_row(db,"SELECT * FROM expenses WHERE id=?",(expense_id,),"expense"))
    if not expense["recurring_series_id"] or expense["lifecycle_state"]!="ACTIVE":
        raise Conflict("only active recurring occurrences can be corrected")
    if db.execute("SELECT 1 FROM expense_payments WHERE expense_id=? AND reversed_at IS NULL",(expense_id,)).fetchone():
        raise Conflict("active expense payment prevents occurrence correction")
    last = db.execute("""SELECT id,event_type,metadata_json FROM lifecycle_events
        WHERE entity_type='EXPENSE' AND entity_id=? ORDER BY id DESC LIMIT 1""",(expense_id,)).fetchone()
    override = db.execute("SELECT id FROM occurrence_overrides WHERE expense_id=? AND removed_at IS NULL",
                          (expense_id,)).fetchone()
    source = target = None
    prior = None
    current_date = expense["due_date"]
    if expense["planned_payment_method"]=="CREDIT_CARD":
        source = _invoice(db,expense["invoice_id"])
        if source["card_id"]!=expense["card_id"] or source["total_cents"]<expense["amount_cents"]:
            raise Conflict("source invoice does not support the correction")
        if db.execute("""SELECT 1 FROM finance_projection_current_links
            WHERE right_ref=json_array('LOCAL_CARD',?) LIMIT 1""",(str(expense_id),)).fetchone():
            raise Conflict("confirmed reconciliation protects the card occurrence")
        current_date = source["due_date"]
    if reverse_event is not None:
        if not last or last["id"]!=reverse_event or last["event_type"]!="OCCURRENCE_DUE_DATE_CORRECTED":
            raise Conflict("a later occurrence event prevents reversal")
        prior = json.loads(last["metadata_json"])
        if (prior["after"]!=current_date or prior["to_invoice_id"]!=expense["invoice_id"]
            or prior["amount_cents"]!=expense["amount_cents"] or prior["card_id"]!=expense["card_id"]
            or prior["override_id"] is not None and (not override or override[0]!=prior["override_id"])):
            raise Conflict("occurrence state has changed since the correction")
        proposed = prior["before"]
        if source:
            target = _invoice(db,prior["from_invoice_id"])
    else:
        proposed = new_due_date.isoformat()
        if source and proposed!=current_date:
            options = db.execute("SELECT id FROM invoices WHERE card_id=? AND due_date=? ORDER BY id LIMIT 2",
                                 (expense["card_id"],proposed)).fetchall()
            if len(options)!=1:
                raise Conflict("due date must identify one existing invoice for the same card")
            target = _invoice(db,options[0]["id"])
    if target and (target["card_id"]!=expense["card_id"] or target["due_date"]!=proposed):
        raise Conflict("target invoice no longer matches the correction")
    if proposed==current_date:
        raise Conflict("occurrence already has that due date")
    amount = expense["amount_cents"]
    invoices = [] if not source else [{**invoice,"total_after_cents":invoice["total_cents"]+delta}
                                   for invoice,delta in ((source,-amount),(target,amount))]
    digest = canonical_payload_hash([expense,dict(last) if last else None,override[0] if override else None,
                                    source,target,proposed,reverse_event])
    return {"expense_id":expense_id,"series_id":expense["recurring_series_id"],"card_id":expense["card_id"],
            "amount_cents":amount,"before":current_date,"after":proposed,"invoices":invoices,
            "from_invoice_id":source["id"] if source else None,"to_invoice_id":target["id"] if target else None,
            "digest":digest,"reverse_event":reverse_event,"override_id":override[0] if override else None,
            "release_override":prior["override_id"] if prior else None}


def confirm(db, *, expense_id, new_due_date, reverse_event, digest, actor, correlation_id, clock, key):
    payload = {"expense_id":expense_id,"new_due_date":new_due_date.isoformat() if new_due_date else None,
               "reverse_event":reverse_event,"digest":digest}

    def effect():
        plan = preview(db,expense_id,new_due_date,reverse_event)
        if plan["digest"]!=digest:
            raise Conflict("occurrence due-date preview is stale")
        created_override = None
        if reverse_event is None and plan["override_id"] is None:
            created_override = create_occurrence_override(db,expense_id=expense_id,reason="DUE_DATE_ONLY_THIS",
                                                          actor=actor,correlation_id=correlation_id,clock=clock)
        if plan["to_invoice_id"]:
            move_card_expense(db,expense_id=expense_id,target_invoice_id=plan["to_invoice_id"],actor=actor,
                              correlation_id=correlation_id,clock=clock,preserve_empty_source=True)
        else:
            db.execute("UPDATE expenses SET due_date=?,updated_at=? WHERE id=?",
                       (plan["after"],utc_text(clock.now_utc()),expense_id))
        if plan["release_override"]:
            remove_occurrence_override(db,override_id=plan["release_override"],reason="DUE_DATE_REVERSED",
                                       actor=actor,correlation_id=correlation_id,clock=clock)
        event_type = "OCCURRENCE_DUE_DATE_CORRECTED" if reverse_event is None else "OCCURRENCE_DUE_DATE_REVERSED"
        metadata = {field:plan[field] for field in ("before","after","amount_cents","card_id",
                                                     "from_invoice_id","to_invoice_id","reverse_event")}
        event = audit_event(db,"EXPENSE",expense_id,event_type,actor,correlation_id,clock,
                            {**metadata,"override_id":created_override})
        return "EXPENSE",expense_id,{"expense_id":expense_id,"event":event,"due_date":plan["after"]}

    result,replayed = execute_financial(db,client_id=actor,operation="occurrence_due_date",key=key,
                                        payload=payload,clock=clock,effect=effect)
    return {"expense_id":expense_id,**{field:result[field] for field in ("event","due_date") if field in result},
            "replayed":replayed}
