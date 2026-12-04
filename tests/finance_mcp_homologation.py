"""Build or serve a marked, isolated Stage 3.3 fixture on loopback."""
import argparse
from contextlib import closing
from datetime import date, datetime, timezone
import json
from pathlib import Path
import socket
import sqlite3
from unittest.mock import patch
from wsgiref.simple_server import make_server

from finance_v2.api import Application
from finance_v2.authorization import FINANCE_SCOPES
from finance_v2.config import ExternalClientCredential, PluggyConnection, Settings
from finance_v2.db import connect
from finance_v2.domain.clock import FixedClock
from finance_v2.domain.recurrence import create_series
from finance_v2.migrations import require_current_schema

MARKER = "FINANCE-MCP-HOMOLOGATION/1"
DATABASE = "synthetic-stage33.sqlite3"
PORT = 18766
CLOCK = FixedClock(datetime(2026, 12, 31, 12, tzinfo=timezone.utc), "UTC")
OWNER = "synthetic-stage33-local-owner"
CLIENT = "synthetic-stage33-local-client"
LEGACY = "synthetic-stage33-local-legacy"
PERIOD = {"start": "2026-10-01", "end": "2026-10-31"}


def build(folder):
    from test_mcp_management import ManagementTests

    folder.mkdir(parents=False, exist_ok=False)
    source = ManagementTests()
    try:
        source.setUp()
        payment = source.fixture.official_expense(2700)
        source.fixture.transaction("fixture-salary", 500, "SALARY", direction="CREDIT")
        source.fixture.transaction("fixture-pending", 55)
        imported = source.fixture.transaction("fixture-merchant", 27, "EXPENSE")
        link = source.fixture.link("MANUAL_IMPORT", imported, payment, "27")
        revenue = source.tool("create_revenue", {"description": "Receita a receber", "amount_cents": 15000,
            "competence_date": PERIOD["start"], "expected_on": PERIOD["end"], "category_id": 900,
            "account_id": 900, "idempotency_key": "stage33-fixture-revenue"})
        source.tool("create_installment_series", {"description": "Compra em três parcelas", "total_cents": 10000,
            "count": 3, "purchase_date": "2026-10-10", "payment_method": "PIX", "account_id": 900,
            "category_id": 900, "first_due_date": "2026-11-10", "idempotency_key": "stage33-fixture-installment"})
        source.tool("create_revenue_series", {"description": "Receita recorrente sintética", "amount_cents": 3500,
            "start_date": "2026-10-10", "frequency": "MONTHLY", "expected_day": 10, "category_id": 900,
            "account_id": 900, "idempotency_key": "stage33-fixture-revenue-series"})
        source.tool("save_classification_rule", {"revision": 0, "rule": source.fixture.case.customize("Movimento fixture-rule"),
            "idempotency_key": "stage33-fixture-rule"})
        source.fixture.case.write("INSERT INTO cards VALUES(900,'Cartão sintético',1,'MANUAL',NULL)")
        source.fixture.case.write("INSERT INTO card_calendar_versions(card_id,effective_from,closing_day,due_day) VALUES(900,'2026-10-01',10,20)")
        source.fixture.case.write("""INSERT INTO invoices(id,card_id,closing_date,due_date,period_start,period_end,state,
            closed_total_cents,payment_mode,created_at,closed_at)
            VALUES(900,900,'2026-10-10','2026-10-20','2026-09-11','2026-10-10','CLOSED',1800,'MANUAL',
                   '2026-10-10T12:00:00Z','2026-10-10T12:00:00Z')""")
        with closing(connect(source.settings.database_path)) as db:
            create_series(db, start_date=date(2026,10,5), end_date=date(2026,12,5),
                description="Despesa recorrente sintética", category_id=900, frequency="MONTHLY", base_day=5,
                amount_cents=700, payment_method="PIX", account_id=900, card_id=None, due_rule="SAME_DAY",
                due_offset_days=None, due_day=None, tags=(), actor="SYNTHETIC", correlation_id="stage33-fixture",
                clock=CLOCK, materialize_through=date(2026,12,5))
        report = source.tool("get_adjusted_projection", {**PERIOD, "view": "cards"})
        with closing(connect(source.settings.database_path)) as db, closing(sqlite3.connect(folder / DATABASE)) as target:
            db.backup(target)
        marker = {"fixture": MARKER, "database": DATABASE, "schema": 20, "period": PERIOD,
                  "expected": {"contract": report["contract"], "local_revenue": revenue["id"], "manual_invoice": 900,
                               "open_finance_link": link["id"], "currencies": report["currencies"],
                               "pending_movement": "fixture-pending"}}
        (folder / "fixture.json").write_text(json.dumps(marker, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    finally:
        source.doCleanups()


def serve(folder):
    marker = json.loads((folder / "fixture.json").read_text(encoding="utf-8"))
    if marker.get("fixture") != MARKER or marker.get("database") != DATABASE or marker.get("schema") != 20:
        raise SystemExit("Only the Stage 3.3 synthetic fixture is supported")
    db = folder / DATABASE
    if db.is_symlink() or not db.is_file():
        raise SystemExit("Synthetic fixture database is missing")
    require_current_schema(db)
    candidate = Settings(db, "UTC", "127.0.0.1", PORT, 1000, ui_token=OWNER, open_finance_auto_sync_allowed=False,
        external_clients=(ExternalClientCredential("synthetic-stage33", CLIENT, FINANCE_SCOPES),
                          ExternalClientCredential("synthetic-legacy", LEGACY, frozenset({"finance:read"}))),
        pluggy_connections=(PluggyConnection("bank-test", "Banco sintético", "synthetic-client",
                                              "synthetic-secret", "item-test", True),))
    with patch.object(socket.socket, "connect", side_effect=AssertionError("OUTBOUND_NETWORK_DISABLED")):
        with make_server("127.0.0.1", PORT, Application(candidate, CLOCK)) as server:
            print(f"Fixture sintética em http://127.0.0.1:{PORT}/app/", flush=True)
            server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "serve"))
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    (build if args.action == "build" else serve)(args.folder.absolute())
