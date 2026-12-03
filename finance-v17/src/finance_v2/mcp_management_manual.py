"""Explicit MCP bindings to canonical manual-finance operations."""
from contextlib import closing

from .authorization import CATALOG_WRITE, MANAGEMENT_READ, MANAGEMENT_WRITE
from .domain.revenue_recurrence import FREQUENCIES
from .domain.support import require_row
from .idempotency import canonical_payload_hash
from .mcp_management_contract import (BOOL, DATE, ID, KEY, ManagementError, Tool, array, choices, nullable,
                                      obj, query_string, string)

PERIOD = {"start": DATE, "end": DATE}
PAGE = {"page": {**ID, "maximum": 10_000_000}, "page_size": choices(25, 50, 100)}
MONTH = {"type": "string", "pattern": "[0-9]{4}-(0[1-9]|1[0-2])"}
NAME = string(80)
CENTS = {**ID, "maximum": 999_999_999_999, "description": "Integer cents."}
DAY = {**ID, "maximum": 31}
TAGS = array(ID, 50)
METHOD = choices("CREDIT_CARD", "AUTO_DEBIT", "PIX", "BANK_TRANSFER", "BANK_SLIP", "DEBIT", "CASH")
ID_SCHEMA = obj({"id": ID}, ("id",))


def _route(operation, write):
    def execute(app, identity, arguments, request_id):
        from .api import ROUTES

        route = next(route for route in ROUTES if route.operation == operation)
        params = {"id": arguments["id"]} if "{id}" in route.path else {}
        fields = {k: v for k, v in arguments.items() if k not in {"id", "idempotency_key"}}
        if write:
            fields["correlation_id"] = "mcp:" + canonical_payload_hash([identity.client_id, operation, arguments["idempotency_key"]])
        query = query_string(fields) if not write else {}
        if "requires_attention" in query:
            query["requires_attention"] = [str(fields["requires_attention"]).lower()]
        payload, status = app.dispatch(route, params, identity, fields if write else {}, query,
                                       arguments.get("idempotency_key"))
        if status >= 400:
            raise ManagementError("OPERATION_FAILED", status)
        return payload
    return execute


def read(name, domain, op, description, schema=None):
    return Tool(name, domain, MANAGEMENT_READ, description, schema or obj(),
                _route(op, False), canonical=op)


def write(name, domain, scope, op, description, properties, required):
    return Tool(name, domain, scope, description, obj({**properties, "idempotency_key": KEY},
                (*required, "idempotency_key")), _route(op, True), write=True, canonical=op)


def _category(app, identity, arguments, request_id):
    with closing(app.db()) as db:
        db.execute("BEGIN")
        cid = arguments["id"]
        row = require_row(db, "SELECT id,name,active FROM categories WHERE id=?", (cid,), "category")
        events = db.execute("""SELECT id,event_type,actor,correlation_id,metadata_json,created_at
                               FROM lifecycle_events WHERE entity_type='CATEGORY' AND entity_id=? AND id<?
                               ORDER BY id DESC LIMIT 51""", (cid, arguments.get("before", 2**63 - 1))).fetchall()
        dependencies = {table: db.execute(f"SELECT count(*) FROM {table} WHERE category_id=?", (cid,)).fetchone()[0]
                        for table in ("expenses", "revenues", "recurring_series_versions",
                                      "revenue_recurring_series", "revenue_recurring_series_versions",
                                      "of_finance_subcategories")}
        dependencies["classification_events"] = db.execute(
            """SELECT count(*) FROM of_classification_events WHERE json_extract(decision_json,'$.category_id')=?
               OR json_extract(previous_json,'$.category_id')=?""", (cid, cid)).fetchone()[0]
        dependencies["classification_rule_revisions"] = db.execute(
            "SELECT count(*) FROM of_classification_rule_revisions WHERE json_extract(definition_json,'$.result.category_id')=?",
            (cid,)).fetchone()[0]
        return {"category": dict(row), "events": [dict(event) for event in events[:50]],
                "dependencies": dependencies, "before": events[49]["id"] if len(events) > 50 else None}


TOOLS = (
    read("get_aggregates", "manual", "aggregates",
         "Canonical aggregates. Recognized, pending and realized amounts follow different date bases.", obj(PERIOD)),
    read("get_catalog", "catalog", "catalogs", "List active and inactive accounts, categories, tags and cards."),
    Tool("get_category", "catalog", MANAGEMENT_READ, "Read a category by ID and its lifecycle events.",
         obj({"id": ID, "before": ID}, ("id",)), _category, canonical="categories + lifecycle_events"),
    write("rename_category", "catalog", CATALOG_WRITE, "category_rename",
          "Rename a category with its current name as precondition. Preserves its ID and historical references.",
          {"id": ID, "name": NAME, "expected_name": string(4096)}, ("id", "name", "expected_name")),
    read("get_card", "catalog", "card_detail", "Read a manual card, calendar versions and invoices.", ID_SCHEMA),
    write("create_card_calendar", "catalog", CATALOG_WRITE, "card_calendar_create",
          "Create a prospective calendar version with canonical cycle protections.",
          {"id": ID, "effective_from": DATE, "closing_day": DAY, "due_day": DAY},
          ("id", "effective_from", "closing_day", "due_day")),
    read("search_expenses", "expense", "expense_list",
         "Search expenses by competence, category, account, card, tag or payment status.",
         obj({**PERIOD, **PAGE, "search": string(256), "category_id": ID, "account_id": ID, "card_id": ID,
              "tag": ID, "financial_status": choices("overdue", "need_pay", "auto_debit", "paid", "cancelled"),
              "requires_attention": BOOL, "preset": choices("today", "next_7_days", "next_30_days", "current_month")})),
    read("get_expense", "expense", "expense_detail", "Read a manual expense with its recorded payments.", ID_SCHEMA),
    read("get_expense_audit", "expense", "expense_audit", "Read manual expense lifecycle and payment history.", ID_SCHEMA),
    read("list_revenues", "revenue", "revenue_list", "List revenues by competence and receipt status.",
         obj({**PERIOD, **PAGE, "search": string(256), "category_id": ID, "account_id": ID, "tag": ID,
              "status": choices("PENDING", "OVERDUE", "RECEIVED", "CANCELLED")})),
    read("get_revenue", "revenue", "revenue_detail", "Read a revenue, receipt status and receipt history.", ID_SCHEMA),
    read("get_revenue_audit", "revenue", "revenue_audit", "Read revenue events and receipt history.", ID_SCHEMA),
    write("create_revenue", "revenue", MANAGEMENT_WRITE, "revenue_create",
          "Record a pending manual revenue. Check imported movements for duplicates before reporting a receipt.",
          {"description": string(256), "amount_cents": CENTS, "competence_date": DATE, "expected_on": DATE,
           "category_id": ID, "account_id": nullable(ID), "notes": string(1000, 0), "tag_ids": TAGS},
          ("description", "amount_cents", "competence_date", "expected_on", "category_id")),
    read("list_revenue_series", "recurrence", "revenue_series_list", "Read recurring revenue series and forecasts.",
         obj({"month": MONTH})),
    read("get_revenue_series", "recurrence", "revenue_series_detail",
         "Read versions, occurrences and events for a recurring revenue series.", ID_SCHEMA),
    write("create_revenue_series", "recurrence", MANAGEMENT_WRITE, "revenue_series_create",
          "Create a recurring revenue schedule in the canonical scheduler.",
          {"description": string(256), "amount_cents": CENTS, "start_date": DATE, "end_date": DATE,
           "frequency": choices(*sorted(FREQUENCIES)), "expected_day": DAY, "category_id": ID,
           "account_id": nullable(ID), "tag_ids": TAGS},
          ("description", "amount_cents", "start_date", "frequency", "expected_day", "category_id")),
    read("list_installments", "installment", "installments_list", "Read installment series and next installments.",
         obj({"month": MONTH})),
    read("get_installment_series", "installment", "installments_detail",
         "Read individual installments, status and series audit events.", ID_SCHEMA),
    write("create_installment_series", "installment", MANAGEMENT_WRITE, "installments_create",
          "Create one linked series using the canonical installment split and rounding.",
          {"description": string(256), "total_cents": CENTS, "count": {**ID, "minimum": 2, "maximum": 60},
           "category_id": ID, "purchase_date": DATE, "payment_method": METHOD, "account_id": ID,
           "card_id": ID, "first_due_date": DATE, "tag_ids": TAGS},
          ("description", "total_cents", "count", "category_id", "purchase_date", "payment_method")),
    read("list_invoices", "invoice", "invoice_list", "Read manual invoices by due dates or card.",
         obj({**PERIOD, **PAGE, "card_id": ID, "state": choices("OPEN", "CLOSED", "PAID", "CANCELLED"),
              "requires_attention": BOOL})),
    read("get_invoice", "invoice", "invoice_detail", "Read a manual invoice, linked purchases and payments.", ID_SCHEMA),
    read("get_invoice_audit", "invoice", "invoice_audit", "Read manual invoice payments and total revisions.", ID_SCHEMA),
)
