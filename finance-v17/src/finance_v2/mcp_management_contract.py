"""Closed contracts for finance management tools."""
from dataclasses import dataclass
from datetime import date
import hashlib
import hmac
import re
import time
from typing import Callable

from .authorization import CLASSIFICATION_WRITE, OPEN_FINANCE_READ, READ_SCOPE, RECONCILIATION_WRITE
from .idempotency import canonical_payload_hash

CONFIRMATION_SECONDS = 600
BOOL = {"type": "boolean"}
DATE = {"type": "string", "format": "date"}
ID = {"type": "integer", "minimum": 1, "maximum": 2**63 - 1}
REVISION = {"type": "integer", "minimum": 1, "maximum": 2**31 - 1}
TOKEN = {"type": "string", "pattern": r"^\d{1,12}\.[0-9a-f]{64}$"}
DIGEST = {"type": "string", "pattern": r"^[0-9a-f]{64}$"}
CURRENCY = {"type": "string", "pattern": r"^[A-Z]{3}$"}
KEY = {"type": "string", "pattern": r"^[!-~]{16,128}$"}


class ManagementError(Exception):
    def __init__(self, code, status=422, message=None):
        super().__init__(message or code)
        self.code, self.status = code, status


def obj(properties=None, required=()):
    return {"type": "object", "properties": properties or {}, "required": list(required),
            "additionalProperties": False}


def string(maximum, minimum=1):
    return {"type": "string", "minLength": minimum, "maxLength": maximum}


def choices(*values):
    return {"enum": list(values)}


def array(item, maximum, minimum=0):
    return {"type": "array", "items": item, "minItems": minimum, "maxItems": maximum}


def nullable(schema):
    return {**schema, "type": [schema["type"], "null"]}


def _valid(value, schema):
    if "enum" in schema and not any(type(value) is type(v) and value == v for v in schema["enum"]):
        return False
    kind = {dict: "object", list: "array", str: "string", int: "integer",
            bool: "boolean", type(None): "null"}.get(type(value))
    expected = schema.get("type", kind)
    if kind is None or kind not in (expected if isinstance(expected, list) else [expected]):
        return False
    if kind == "object":
        fields = schema.get("properties", {})
        return (set(schema.get("required", ())) <= value.keys() <= fields.keys()
                and all(_valid(v, fields[k]) for k, v in value.items()))
    if kind == "array":
        return schema["minItems"] <= len(value) <= schema["maxItems"] and all(
            _valid(v, schema["items"]) for v in value)
    if kind == "integer":
        return schema.get("minimum", value) <= value <= schema.get("maximum", value)
    if kind == "string":
        if not schema.get("minLength", 0) <= len(value) <= schema.get("maxLength", 4096):
            return False
        if not all(char.isprintable() for char in value):
            return False
        if "pattern" in schema and not re.fullmatch(schema["pattern"], value, re.ASCII):
            return False
        if schema.get("format") == "date":
            try:
                return date.fromisoformat(value).isoformat() == value
            except ValueError:
                return False
    return True


@dataclass(frozen=True)
class Tool:
    name: str
    domain: str
    scope: str
    description: str
    schema: dict
    execute: Callable
    write: bool = False
    destructive: bool = False
    phase: str | None = None
    canonical: str | None = None

    @property
    def scopes(self):
        scopes = frozenset((READ_SCOPE, self.scope))
        if self.scope in {CLASSIFICATION_WRITE, RECONCILIATION_WRITE}:
            return scopes | {OPEN_FINANCE_READ}
        return scopes

    def definition(self):
        return {"name": "finance_" + self.name, "description": self.description,
                "inputSchema": self.schema, "annotations": {"readOnlyHint": not self.write,
                "destructiveHint": self.destructive, "idempotentHint": True}}

    def call(self, app, identity, arguments, request_id):
        missing = self.scopes - identity.capabilities
        if identity.role != "EXTERNAL_CLIENT" or missing:
            raise ManagementError("FORBIDDEN", 403, "Required scopes: " + " ".join(sorted(self.scopes)))
        if not _valid(arguments, self.schema):
            raise ManagementError("VALIDATION_ERROR", message="Arguments do not match the advertised input schema")
        return self.execute(app, identity, arguments, request_id)


def query_string(arguments):
    return {key: [("1" if value else "0") if type(value) is bool else str(value)]
            for key, value in arguments.items()}


def _proof(app, identity, operation, arguments, evidence, expiry):
    secret = app.settings.ui_token
    if not secret:
        raise ManagementError("CONFIRMATION_UNAVAILABLE", 503)
    fingerprint = canonical_payload_hash(["finance-mcp-management/1", identity.client_id,
                                         operation, arguments, evidence, expiry])
    return hmac.new(secret.encode(), fingerprint.encode("ascii"), hashlib.sha256).hexdigest()


def issue_confirmation(app, identity, operation, arguments, evidence):
    expiry = int(time.time()) + CONFIRMATION_SECONDS
    mac = _proof(app, identity, operation, arguments, evidence, expiry)
    return {"confirmation_token": f"{expiry}.{mac}", "expires_at_epoch": expiry}


def check_confirmation(app, identity, operation, arguments, evidence, token):
    expiry_text, mac = token.split(".")
    expiry = int(expiry_text)
    expected = _proof(app, identity, operation, arguments, evidence, expiry)
    if expiry <= int(time.time()) or not hmac.compare_digest(mac, expected):
        raise ManagementError("CONFIRMATION_STALE", 409, "Request a new preview as the same client")
