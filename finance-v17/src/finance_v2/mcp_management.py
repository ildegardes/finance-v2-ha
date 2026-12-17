"""Registry and transport adapter for management tool contracts."""
import logging
from secrets import token_hex
import sqlite3

from . import __version__
from .api import HttpError
from .authorization import MANAGEMENT_SCOPES
from .domain.errors import Conflict, DomainError, NotFound
from .idempotency import IdempotencyConflict, InvalidIdempotencyKey
from .mcp_management_classification import TOOLS as CLASSIFICATION_TOOLS
from .mcp_management_reconciliation_batch import TOOLS as RECONCILIATION_BATCH_TOOLS
from .mcp_management_bulk_rules import TOOLS as RULE_BATCH_TOOLS
from .mcp_management_taxonomy import TOOLS as TAXONOMY_TOOLS
from .mcp_management_contract import CONFIRMATION_SECONDS, ManagementError, Tool, obj
from .mcp_management_manual import TOOLS as MANUAL_TOOLS
from .mcp_management_open_finance import TOOLS as OPEN_FINANCE_TOOLS
from .mcp_management_occurrence import TOOLS as OCCURRENCE_TOOLS
from .mcp_management_settlement import TOOLS as SETTLEMENT_TOOLS
from .open_finance import SyncError
from .open_finance_bulk import DEFAULT_LIMIT, MAX_LIMIT, PAGE_LIMIT
from .open_finance_bulk_reconciliation import LIMIT as RECONCILIATION_LIMIT
from .open_finance_bulk_rules import MAX_BATCH as RULE_BATCH_LIMIT
from .asset_classes import TOOLS as ASSET_TOOLS
from .open_finance_instrument_evidence import TOOLS as INSTRUMENT_TOOLS

LOGGER = logging.getLogger(__name__)
CONTRACT = "FINANCE-MCP-MANAGEMENT/1"


def _context(app, identity, arguments, request_id):
    tools = [tool for tool in TOOLS.values() if tool.scopes <= identity.capabilities]
    return {"server_version": __version__, "contract": CONTRACT, "legacy_tools": 17,
            "granted_scopes": sorted(identity.capabilities), "domains": sorted({tool.domain for tool in tools}),
            "features": {"adjusted_projection": any(tool.domain == "adjusted" for tool in tools),
                         "confirmation": bool(app.settings.ui_token),
                         "snaptrade_configured": app.settings.snaptrade_enabled and any(
                             tool.domain == "investment" for tool in tools)},
            "limits": {"page_sizes": [25, 50, 100], "classification_selection": 100,
                       "bulk_classification_default": DEFAULT_LIMIT,"bulk_classification_max": MAX_LIMIT,
                       "bulk_classification_page_max": PAGE_LIMIT,
                       "bulk_reconciliation_max": RECONCILIATION_LIMIT,
                       "bulk_rule_max": RULE_BATCH_LIMIT,
                       "taxonomy_page_max": 50, "asset_class_batch_max": 100, "asset_class_page_size": 50,
                       "confirmation_seconds": CONFIRMATION_SECONDS},
            "confirmation_tools": [tool.definition()["name"] for tool in tools if tool.phase == "confirm"]}


_CONTEXT = Tool("get_management_context", "context", "finance:read",
                "Read contract version, granted capabilities and enabled management domains.", obj(), _context)
TOOLS = {tool.definition()["name"]: tool for tool in
         (_CONTEXT, *MANUAL_TOOLS, *OPEN_FINANCE_TOOLS, *CLASSIFICATION_TOOLS, *SETTLEMENT_TOOLS, *OCCURRENCE_TOOLS,
          *RECONCILIATION_BATCH_TOOLS, *RULE_BATCH_TOOLS, *TAXONOMY_TOOLS, *INSTRUMENT_TOOLS, *ASSET_TOOLS)}


def discover(identity):
    if not identity.capabilities & MANAGEMENT_SCOPES:
        return []
    return [tool.definition() for tool in TOOLS.values() if tool.scopes <= identity.capabilities]


def invoke(tool, app, identity, arguments, request_id):
    if tool is _CONTEXT and not identity.capabilities & MANAGEMENT_SCOPES:
        raise HttpError(403, "FORBIDDEN", "Management context requires a management capability")
    request_id = token_hex(16)
    try:
        payload = tool.call(app, identity, arguments, request_id)
    except ManagementError as error:
        raise HttpError(error.status, error.code, str(error)) from None
    except SyncError as error:
        raise HttpError(error.status, error.code, error.code) from None
    except IdempotencyConflict:
        raise HttpError(409, "IDEMPOTENCY_CONFLICT", "Use the original request for this key") from None
    except InvalidIdempotencyKey:
        raise HttpError(422, "INVALID_IDEMPOTENCY_KEY", "Expected 16–128 visible ASCII characters") from None
    except NotFound as error:
        raise HttpError(404, error.code, "Resource not found") from None
    except Conflict as error:
        raise HttpError(409, error.code, "Resource conflicts with the current state") from None
    except DomainError as error:
        raise HttpError(422, error.code, "Request violates a finance domain constraint") from None
    except sqlite3.IntegrityError:
        raise HttpError(409, "CONFLICT", "Request conflicts with a stored resource") from None
    except (sqlite3.Error, FileNotFoundError):
        LOGGER.error("Management storage failure request_id=%s", request_id)
        raise HttpError(503, "STORAGE_UNAVAILABLE", "Finance storage unavailable") from None
    except HttpError:
        raise
    except Exception as error:
        LOGGER.error("Management failure type=%s request_id=%s", type(error).__name__, request_id)
        raise HttpError(500, "INTERNAL_ERROR", "Management operation failed") from None
    return {"content": [{"type": "text", "text": "Finance result is in structuredContent."}],
            "structuredContent": payload, "isError": False}
