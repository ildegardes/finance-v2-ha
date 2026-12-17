from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import sqlite3
from types import SimpleNamespace

from .db import connect


PROJECT_ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = PROJECT_ROOT / "migrations"
V16_SCHEMA_SHA256 = "4d007847de4a76b0d190de065782831e94a1de698feedb8be0cb14e42df014b7"


class MigrationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    path: Path
    expected_sha256: str
    rebuilds_tables: bool = False


MIGRATIONS = (
    Migration(1, "v16_schema", MIGRATIONS_DIR / "001_v16_schema.sql", V16_SCHEMA_SHA256),
    Migration(2, "v17_revenues", MIGRATIONS_DIR / "002_v17_revenues.sql", "e4c8972dbfe6271f0ad02897ffddf5b1a3544ee5074b7315f390f1e9bd2b70c0"),
    Migration(3, "v17_recurring_revenues", MIGRATIONS_DIR / "003_v17_recurring_revenues.sql", "f5f6d6aabf85f66b1af2e44436e193404ec2fe6b6078edb559272ac6166c6fd6"),
    Migration(4, "v17_multimethod_installments", MIGRATIONS_DIR / "004_v17_multimethod_installments.sql", "500b389c804c259e5953b7e4719e07ff543e65d0edf5d4c8ccb0b908f92620c8", True),
    Migration(5, "v17_expense_tombstone", MIGRATIONS_DIR / "005_v17_expense_tombstone.sql", "7d29c5151ad4703001f2c1f76482a48650efd2d92e8976d7b93c3c54282b2f86", True),
    Migration(6, "v17_revenue_recurrence_versions", MIGRATIONS_DIR / "006_v17_revenue_recurrence_versions.sql", "e7daa63b8b8174d416368062832efc9ef57fbd841958311b3dbd3bc4ac8fc421"),
    Migration(7, "v17_oauth_foundation", MIGRATIONS_DIR / "007_v17_oauth_foundation.sql", "a7d135cfd7dda6f11a6d5a28317c24d7fb8b7476e73f70d3e0005bacfc5dd924"),
    Migration(8, "v17_oauth_refresh", MIGRATIONS_DIR / "008_v17_oauth_refresh.sql", "3b2d818b0bceba9c57cb882e149a546e781dee7dcb21f6ce0c4e9e006b6b111a"),
    Migration(9, "open_finance_foundation", MIGRATIONS_DIR / "009_open_finance_foundation.sql", "f40bf2a455caa70925c008ebc13cb9c36dbf4fb2cee7ac309b3015c7f7975e72"),
    Migration(10, "open_finance_coverage", MIGRATIONS_DIR / "010_open_finance_coverage.sql", "4608c15b0977c166cda3ec7112e20d67bdf091706ab2c8ad860930d2b02fec9e"),
    Migration(11, "open_finance_domain_links", MIGRATIONS_DIR / "011_open_finance_domain_links.sql", "8fcee297fb2d8e9ccee6b98c154d7f147ab83d48d991d9e1113819128a5dda65"),
    Migration(12, "open_finance_registry", MIGRATIONS_DIR / "012_open_finance_registry.sql", "33b959d3c16eeb7bbd3559b0d8fa53dbc30a5d942742d7fa629f64bdaab1fc86"),
    Migration(13, "open_finance_classification", MIGRATIONS_DIR / "013_open_finance_classification.sql", "58b1e585ab73cb27f77bb5b43311092645a84e2b45b84469c9e3179150e2745a"),
    Migration(14, "open_finance_portfolio", MIGRATIONS_DIR / "014_open_finance_portfolio.sql", "e3a1a67be487f2898686ce3d1cd9f68534ca7710aac83e32b8f15d84da9996de"),
    Migration(15, "open_finance_sync_preferences", MIGRATIONS_DIR / "015_open_finance_sync_preferences.sql", "35e3a9477f8749781ca9c840115f35ab5e198cb0fbda688faddc5fa8700e4f6b"),
    Migration(16, "open_finance_snaptrade", MIGRATIONS_DIR / "016_open_finance_snaptrade.sql", "f9a0a0d980e0f4dd4e686a00ba44b28d74c1049c9618a80d20bbd94b2686096f"),
    Migration(17, "open_finance_classification_contract", MIGRATIONS_DIR / "017_open_finance_classification_contract.sql", "de56d12ae2881738e44c55151e52eba4fe6c47ca0d1c068fc2130d157ce920f8"),
    Migration(18, "finance_projection_links", MIGRATIONS_DIR / "018_finance_projection_links.sql", "57d6b39e3be61ba7c8d4fd8a55077ac70243eb99de662f3742b2ac14dc3b2202"),
    Migration(19, "mcp_management_scopes", MIGRATIONS_DIR / "019_mcp_management_scopes.sql", "07935e1c7459041d179bf0539f3a52f7853e98d672fb0dd12fb88047861e674e"),
    Migration(20, "prospective_classification_audit", MIGRATIONS_DIR / "020_prospective_classification_audit.sql", "9d1494cfdb80a636f70154ed261b0fc6800ec1149cf41fa2b39427e80a42f0c4"),
    Migration(21, "operational_classification", MIGRATIONS_DIR / "021_operational_classification.sql", "550ba18e3989aab413740ab9415efef97632257cdd50b14873daec1571c8101b"),
    Migration(22, "financial_batch_audit", MIGRATIONS_DIR / "022_financial_batch_audit.sql", "216fb88425cdf789610bbd3269e5c8198e7ed8da38cacc7ad0cd7e64edfbede9", True),
    Migration(23, "instrument_evidence", MIGRATIONS_DIR / "023_instrument_evidence.sql", "7640118648dfa4b8a356f61a1a3d900767e36775ea29cf9df306a6cc38da85e2"),
    Migration(24, "asset_classes", MIGRATIONS_DIR / "024_asset_classes.sql", "943da1f37aa7de34b50889b72bb4f80f1ed09ef45aaa3e417038d2cde3c2e65b"),
)


def _digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _ensure_history(connection: sqlite3.Connection) -> None:
    connection.execute(
        """CREATE TABLE IF NOT EXISTS _finance_v2_schema_migrations(
        version INTEGER PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        sha256 TEXT NOT NULL CHECK(length(sha256)=64),
        applied_at TEXT NOT NULL CHECK(
          strftime('%Y-%m-%dT%H:%M:%SZ',applied_at) IS NOT NULL
          AND applied_at=strftime('%Y-%m-%dT%H:%M:%SZ',applied_at,'+0 seconds')
        )
        )"""
    )


def migrate(database_path: Path, busy_timeout_ms: int = 5000) -> list[int]:
    connection = connect(database_path, busy_timeout_ms, allow_create=True)
    applied_now: list[int] = []
    try:
        _ensure_history(connection)
        applied = {
            row["version"]: row
            for row in connection.execute(
                "SELECT version,name,sha256 FROM _finance_v2_schema_migrations ORDER BY version"
            )
        }
        known_versions = {migration.version for migration in MIGRATIONS}
        unknown = set(applied) - known_versions
        if unknown:
            raise MigrationError(f"database contains unknown migration versions: {sorted(unknown)}")
        expected_history = [item.version for item in MIGRATIONS[:len(applied)]]
        current_version = connection.execute("PRAGMA user_version").fetchone()[0]
        if sorted(applied) != expected_history or current_version != (expected_history[-1] if expected_history else 0):
            raise MigrationError("database version and migration history are inconsistent")
        for migration in MIGRATIONS:
            actual_hash = _digest(migration.path)
            if actual_hash != migration.expected_sha256:
                raise MigrationError(
                    f"migration {migration.version} checksum mismatch: {actual_hash}"
                )
            previous = applied.get(migration.version)
            if previous:
                if previous["name"] != migration.name or previous["sha256"] != actual_hash:
                    raise MigrationError(f"migration {migration.version} history is inconsistent")
                continue
            if migration.name == "open_finance_registry":
                from .open_finance import SyncError
                from .open_finance_recovery import SantanderBindingRecovery
                recovery = SantanderBindingRecovery(SimpleNamespace(database_path=database_path))
                try:
                    pending = recovery.pending_receipts(recovery.records())
                except (OSError, SyncError):
                    raise MigrationError("legacy Santander audit could not be verified") from None
                if pending:
                    raise MigrationError("reconcile the pending Santander audit on schema 11 before upgrading")
            sql = migration.path.read_text(encoding="utf-8")
            escaped_name = migration.name.replace("'", "''")
            script = (
                "BEGIN IMMEDIATE;\n"
                + sql
                + "\nCREATE TEMP TABLE _migration_fk_assert(ok INTEGER CHECK(ok=1));\nINSERT INTO _migration_fk_assert SELECT NOT EXISTS(SELECT 1 FROM pragma_foreign_key_check);\nDROP TABLE _migration_fk_assert;\n"
                + "\nINSERT INTO _finance_v2_schema_migrations(version,name,sha256,applied_at) "
                + f"VALUES({migration.version},'{escaped_name}','{actual_hash}',strftime('%Y-%m-%dT%H:%M:%SZ','now'));\n"
                + f"PRAGMA user_version={migration.version};\nCOMMIT;"
            )
            try:
                if migration.rebuilds_tables:
                    connection.execute("PRAGMA foreign_keys=OFF")
                connection.executescript(script)
            except sqlite3.Error as exc:
                if connection.in_transaction:
                    connection.rollback()
                raise MigrationError(f"migration {migration.version} failed: {exc}") from exc
            finally:
                connection.execute("PRAGMA foreign_keys=ON")
            applied_now.append(migration.version)
        return applied_now
    finally:
        connection.close()


def migration_status(connection: sqlite3.Connection) -> dict[str, object]:
    exists = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='_finance_v2_schema_migrations'"
    ).fetchone()
    if not exists:
        return {
            "current_version": 0,
            "expected_version": MIGRATIONS[-1].version if MIGRATIONS else 0,
            "applied_count": 0,
            "expected_count": len(MIGRATIONS),
            "up_to_date": False,
        }
    rows = connection.execute(
        "SELECT version,name,sha256,applied_at FROM _finance_v2_schema_migrations ORDER BY version"
    ).fetchall()
    expected = len(MIGRATIONS)
    return {
        "current_version": rows[-1]["version"] if rows else 0,
        "expected_version": MIGRATIONS[-1].version if MIGRATIONS else 0,
        "applied_count": len(rows),
        "expected_count": expected,
        "up_to_date": connection.execute("PRAGMA user_version").fetchone()[0] == (MIGRATIONS[-1].version if MIGRATIONS else 0) and len(rows) == expected and all(
            row["version"] == migration.version and row["name"] == migration.name and row["sha256"] == migration.expected_sha256
            for row, migration in zip(rows, MIGRATIONS)
        ),
    }


def require_current_schema(database_path: Path) -> None:
    """Read-only startup gate; upgrades remain an explicit migrate operation."""
    connection = sqlite3.connect(database_path.resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        if not migration_status(connection)["up_to_date"]:
            raise MigrationError("unsupported database schema; run explicit migration")
    finally:
        connection.close()
