"""Correct one recurring expense while preserving its occurrence and invoice ledgers."""
import json
from datetime import date

from ..idempotency import canonical_payload_hash
from .clock import utc_text
from .errors import Conflict, ValidationError
from .idempotent import execute_financial
from .invoices import effective_total, get_or_create_open_invoice, move_card_expense, paid_cents, resolve_cycle
from .recurrence import create_occurrence_override, remove_occurrence_override
from .support import audit_event, require_row


def _invoice(db, invoice_id):
    row = require_row(db,"SELECT * FROM invoices WHERE id=?",(invoice_id,),"invoice")
    paid = paid_cents(db,invoice_id)
    if row["state"] not in ("OPEN","CLOSED") or paid:
        raise Conflict("paid or terminal invoice prevents occurrence correction")
    return {"id":invoice_id,"due_date":row["due_date"],"state":row["state"],
            "card_id":row["card_id"],"total_cents":effective_total(db,invoice_id)}


def preview(db, expense_id, new_due_date=None, reverse_event=None, *, new_purchase_date=None, expected_amount_cents=None):
    if sum(value is not None for value in (new_due_date,reverse_event,new_purchase_date))!=1:
        raise ValidationError("provide one due date, purchase date or correction event for reversal")
    expense = dict(require_row(db,"SELECT * FROM expenses WHERE id=?",(expense_id,),"expense"))
    if expected_amount_cents is not None and expected_amount_cents!=expense["amount_cents"]:
        raise Conflict("persisted occurrence amount differs from the expected amount")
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
    create_cycle = None
    purchase_date = expense["expense_date"]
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
            or prior.get("purchase_date_after",purchase_date)!=purchase_date
            or prior["override_id"] is not None and (not override or override[0]!=prior["override_id"])):
            raise Conflict("occurrence state has changed since the correction")
        proposed = prior["before"]
        purchase_date = prior.get("purchase_date_before",purchase_date)
        if source:
            target = _invoice(db,prior["from_invoice_id"])
    elif new_purchase_date is not None:
        purchase_date = new_purchase_date.isoformat()
        proposed = current_date
        if source:
            cycle = {name:value.isoformat() for name,value in resolve_cycle(db,expense["card_id"],new_purchase_date).items()}
            row = db.execute("SELECT id FROM invoices WHERE card_id=? AND closing_date=?",
                             (expense["card_id"],cycle["closing_date"])).fetchone()
            if row:
                target = _invoice(db,row["id"])
            else:
                create_cycle = cycle
                target = {"id":None,"due_date":cycle["due_date"],"state":"PROSPECTIVE",
                          "card_id":expense["card_id"],"total_cents":0}
            proposed = target["due_date"]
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
    if proposed==current_date and purchase_date==expense["expense_date"] and (not target or target["id"]==source["id"]):
        raise Conflict("occurrence already has that due date")
    amount = expense["amount_cents"]
    move = bool(source and target and source["id"]!=target["id"])
    invoices = [{**invoice,"total_after_cents":invoice["total_cents"]+delta}
                for invoice,delta in ((source,-amount),(target,amount))] if move else []
    digest = canonical_payload_hash([expense,dict(last) if last else None,override[0] if override else None,
                                    source,target,proposed,reverse_event,purchase_date,create_cycle,expected_amount_cents])
    return {"expense_id":expense_id,"series_id":expense["recurring_series_id"],"card_id":expense["card_id"],
            "amount_cents":amount,"before":current_date,"after":proposed,"invoices":invoices,
            "from_invoice_id":source["id"] if source else None,"to_invoice_id":target["id"] if target else None,
            "purchase_date_before":expense["expense_date"],"purchase_date_after":purchase_date,
            "logical_occurrence_key":expense["recurrence_occurrence_key"],"series_version_id":expense["recurring_version_id"],
            "prospective_invoice":create_cycle,"move_invoice":move,"ledger_due_date":expense["due_date"],
            "digest":digest,"reverse_event":reverse_event,"override_id":override[0] if override else None,
            "release_override":prior["override_id"] if prior else None}


def confirm(db, *, expense_id, new_due_date, reverse_event, digest, actor, correlation_id, clock, key,
            new_purchase_date=None, expected_amount_cents=None):
    payload = {"expense_id":expense_id,"new_due_date":new_due_date.isoformat() if new_due_date else None,
               "reverse_event":reverse_event,"digest":digest}
    if new_purchase_date is not None:
        payload["new_purchase_date"] = new_purchase_date.isoformat()
    if expected_amount_cents is not None:
        payload["expected_amount_cents"] = expected_amount_cents

    def effect():
        plan = preview(db,expense_id,new_due_date,reverse_event,new_purchase_date=new_purchase_date,
                       expected_amount_cents=expected_amount_cents)
        if plan["digest"]!=digest:
            raise Conflict("occurrence due-date preview is stale")
        created_override = None
        if reverse_event is None and plan["override_id"] is None:
            created_override = create_occurrence_override(db,expense_id=expense_id,reason="DUE_DATE_ONLY_THIS",
                                                          actor=actor,correlation_id=correlation_id,clock=clock)
        if plan["prospective_invoice"]:
            plan["to_invoice_id"] = get_or_create_open_invoice(db,plan["card_id"],date.fromisoformat(
                plan["purchase_date_after"]),clock)
        if plan["move_invoice"]:
            move_card_expense(db,expense_id=expense_id,target_invoice_id=plan["to_invoice_id"],actor=actor,
                              correlation_id=correlation_id,clock=clock,preserve_empty_source=True)
        if not plan["card_id"]:
            db.execute("UPDATE expenses SET due_date=?,updated_at=? WHERE id=?",
                       (plan["after"],utc_text(clock.now_utc()),expense_id))
        if plan["purchase_date_after"]!=plan["purchase_date_before"]:
            db.execute("UPDATE expenses SET expense_date=?,updated_at=? WHERE id=?",
                       (plan["purchase_date_after"],utc_text(clock.now_utc()),expense_id))
        if plan["release_override"]:
            remove_occurrence_override(db,override_id=plan["release_override"],reason="DUE_DATE_REVERSED",
                                       actor=actor,correlation_id=correlation_id,clock=clock)
        event_type = "OCCURRENCE_DUE_DATE_CORRECTED" if reverse_event is None else "OCCURRENCE_DUE_DATE_REVERSED"
        metadata = {field:plan[field] for field in ("before","after","amount_cents","card_id",
                                                     "from_invoice_id","to_invoice_id","reverse_event",
                                                     "purchase_date_before","purchase_date_after")}
        event = audit_event(db,"EXPENSE",expense_id,event_type,actor,correlation_id,clock,
                            {**metadata,"override_id":created_override})
        return "EXPENSE",expense_id,{"expense_id":expense_id,"event":event,"due_date":plan["after"]}

    result,replayed = execute_financial(db,client_id=actor,operation="occurrence_due_date",key=key,
                                        payload=payload,clock=clock,effect=effect)
    return {"expense_id":expense_id,**{field:result[field] for field in ("event","due_date") if field in result},
            "replayed":replayed}
