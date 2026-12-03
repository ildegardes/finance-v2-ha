"""Confirmed records of payments and receipts in the manual ledger."""
from contextlib import closing
from dataclasses import dataclass
from datetime import date
from typing import Callable

from .authorization import SETTLEMENT_WRITE
from .domain.expenses import pay_expense, reverse_expense_payment
from .domain.invoices import effective_total, paid_cents, pay_invoice_idempotent, reverse_invoice_payment_idempotent
from .domain.revenues import receive_revenue_idempotent, reverse_revenue_receipt_idempotent
from .domain.support import require_active, require_row
from .idempotency import canonical_payload_hash
from .mcp_management_contract import (DATE, DIGEST, ID, KEY, TOKEN, ManagementError, Tool, check_confirmation,
                                      choices, issue_confirmation, obj, string)
from .mcp_management_manual import CENTS

CONFIRM = {"confirmation_token": TOKEN, "digest": DIGEST, "confirmed": choices(True), "idempotency_key": KEY}
REVERSE = {"reversed_on": DATE, "reason": string(500)}
BANK_METHOD = choices("PIX", "DEBIT", "BANK_TRANSFER")


@dataclass(frozen=True)
class Settlement:
    name: str
    action: Callable
    entity: str
    table: str
    ledger: str
    foreign_key: str
    fields: dict
    required: tuple
    reverse: bool = False

    def snapshot(self, db, arguments):
        item = None
        if self.reverse:
            item = require_row(db, f"SELECT * FROM {self.ledger} WHERE id=?", (arguments["id"],), "ledger item")
        entity_id = item[self.foreign_key] if item else arguments["id"]
        obligation = require_row(db, f"SELECT * FROM {self.table} WHERE id=?", (entity_id,), self.entity)
        events = [dict(event) for event in db.execute(
            f"SELECT * FROM {self.ledger} WHERE {self.foreign_key}=? ORDER BY id", (entity_id,))]
        before = {"obligation": dict(obligation), "ledger_items": events}
        if self.entity == "invoice":
            before.update(total_cents=effective_total(db, entity_id), paid_cents=paid_cents(db, entity_id))
        if arguments.get("account_id") is not None:
            before["account"] = dict(require_active(db, "accounts", arguments["account_id"]))
        return before, item

    def preview(self, app, identity, arguments, request_id):
        with closing(app.db()) as db:
            db.execute("BEGIN")
            before, item = self.snapshot(db, arguments)
        if item and item["reversed_at"]:
            raise ManagementError("ALREADY_REVERSED", 409)
        digest = canonical_payload_hash(before)
        amount = item["amount_cents"] if item else (
            arguments["amount_cents"] if self.entity == "invoice" else before["obligation"]["amount_cents"])
        proof = issue_confirmation(app, identity, self.name, arguments, digest)
        return {**proof, "digest": digest, "before": before, "proposed": {**arguments, "amount_cents": amount},
                "reverses_prior_record": self.reverse}

    def confirm(self, app, identity, arguments, request_id):
        proposal = {key: value for key, value in arguments.items() if key not in CONFIRM}
        digest = arguments["digest"]
        check_confirmation(app, identity, self.name, proposal, digest, arguments["confirmation_token"])
        params = {key: date.fromisoformat(value) if key.endswith("_on") or key == "new_due_date" else value
                  for key, value in proposal.items() if key != "id"}
        resource = "payment_id" if self.reverse else f"{self.entity}_id"
        if self.entity == "revenue" and self.reverse:
            resource = "receipt_id"
        if self.entity == "invoice" and not self.reverse:
            params["method"] = params.pop("payment_method")
        if self.name == "record_expense_payment":
            params.setdefault("account_id", None)
        params[resource] = proposal["id"]
        key = arguments["idempotency_key"]
        correlation = "mcp:" + canonical_payload_hash([identity.client_id, self.name, key])
        with closing(app.db()) as db:
            def verify(connection):
                before, _ = self.snapshot(connection, proposal)
                if canonical_payload_hash(before) != digest:
                    raise ManagementError("CONFIRMATION_STALE", 409, "Request a new preview for the changed ledger")
            item, replayed = self.action(db, **params, precondition=verify, snapshot_digest=digest,
                                        client_id=identity.client_id, actor=identity.client_id,
                                        correlation_id=correlation, clock=app.clock, idempotency_key=key)
        outcome = "receipt_id" if self.entity == "revenue" else "payment_id"
        return {outcome: item, "replayed": replayed}

    def tools(self):
        fields = {"id": ID, **self.fields}
        required = ("id", *self.required)
        return (
            Tool("preview_" + self.name, "settlement", SETTLEMENT_WRITE,
                 "Review the local ledger entry and its current state. Amounts are integer cents.",
                 obj(fields, required), self.preview, phase="preview", canonical=self.action.__name__),
            Tool("confirm_" + self.name, "settlement", SETTLEMENT_WRITE,
                 "Record the confirmed ledger change locally. This action does not contact a bank.",
                 obj({**fields, **CONFIRM}, (*required, *CONFIRM)), self.confirm, write=True,
                 destructive=self.reverse, phase="confirm", canonical=self.action.__name__),
        )


_SETTLEMENTS = (
    Settlement("record_expense_payment", pay_expense, "expense", "expenses", "expense_payments", "expense_id",
               {"paid_on": DATE, "payment_method": choices("PIX", "DEBIT", "BANK_TRANSFER", "CASH"), "account_id": ID},
               ("paid_on", "payment_method")),
    Settlement("record_revenue_receipt", receive_revenue_idempotent, "revenue", "revenues", "revenue_receipts", "revenue_id",
               {"received_on": DATE, "account_id": ID}, ("received_on", "account_id")),
    Settlement("record_invoice_payment", pay_invoice_idempotent, "invoice", "invoices", "invoice_payments", "invoice_id",
               {"paid_on": DATE, "amount_cents": CENTS, "payment_method": BANK_METHOD, "account_id": ID},
               ("paid_on", "amount_cents", "payment_method", "account_id")),
    Settlement("reverse_expense_payment", reverse_expense_payment, "expense", "expenses", "expense_payments", "expense_id",
               {**REVERSE, "new_due_date": DATE}, tuple(REVERSE), reverse=True),
    Settlement("reverse_revenue_receipt", reverse_revenue_receipt_idempotent, "revenue", "revenues", "revenue_receipts", "revenue_id",
               REVERSE, tuple(REVERSE), reverse=True),
    Settlement("reverse_invoice_payment", reverse_invoice_payment_idempotent, "invoice", "invoices", "invoice_payments", "invoice_id",
               REVERSE, tuple(REVERSE), reverse=True),
)
TOOLS = tuple(tool for settlement in _SETTLEMENTS for tool in settlement.tools())
