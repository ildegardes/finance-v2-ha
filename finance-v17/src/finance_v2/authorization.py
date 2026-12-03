"""Shared capability policy for legacy clients and future OAuth identities."""

READ_SCOPE = "finance:read"
WRITE_SCOPE = "finance:write"
MANAGEMENT_READ = "finance:management:read"
MANAGEMENT_WRITE = "finance:management:write"
CATALOG_WRITE = "finance:catalog:write"
OPEN_FINANCE_READ = "finance:openfinance:read"
CLASSIFICATION_WRITE = "finance:classification:write"
RECONCILIATION_WRITE = "finance:reconciliation:write"
SETTLEMENT_WRITE = "finance:settlement:write"

LEGACY_WRITE_SCOPES = frozenset({READ_SCOPE, WRITE_SCOPE})
MANAGEMENT_SCOPES = frozenset({MANAGEMENT_READ, MANAGEMENT_WRITE, CATALOG_WRITE, OPEN_FINANCE_READ,
                              CLASSIFICATION_WRITE, RECONCILIATION_WRITE, SETTLEMENT_WRITE})
FINANCE_SCOPES = LEGACY_WRITE_SCOPES | MANAGEMENT_SCOPES


def required_capabilities(*, write: bool = False) -> frozenset[str]:
    return LEGACY_WRITE_SCOPES if write else frozenset({READ_SCOPE})


def missing_capabilities(capabilities: frozenset[str], *, write: bool = False) -> frozenset[str]:
    return required_capabilities(write=write) - capabilities
