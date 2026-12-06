"""Scoped classification and reconciliation workflows."""
from contextlib import closing

from .authorization import CATALOG_WRITE, CLASSIFICATION_WRITE, OPEN_FINANCE_READ, RECONCILIATION_WRITE
from .mcp_management_contract import (BOOL, CURRENCY, DIGEST, ID, KEY, REVISION, TOKEN, ManagementError,
                                      Tool, array, check_confirmation, choices, issue_confirmation, nullable,
                                      obj, query_string, string)
from .mcp_management_manual import PERIOD
from .mcp_management_open_finance import CONNECTION, NATURE, PROJECTION, pick, safe_output
from .open_finance import OpenFinanceService
from .open_finance_classification import MATCH_MODES, PROVENTS, TICKER_SCHEMA
from .open_finance_classification_admin import ClassificationAdmin
from .open_finance_bulk import CONFIDENCE, MAX_LIMIT, PAGE_LIMIT, MAX_MATCHES
from .open_finance_reconciliation import BASIS_FIELDS, LEGACY_LINK_KINDS, execute as reconcile

IDENTITY = obj({"connection_id": CONNECTION, "account_id": string(200), "transaction_id": string(200)},
               ("connection_id", "account_id", "transaction_id"))
SELECTION = obj({"identity": IDENTITY, "event": nullable(ID)}, ("identity", "event"))
HEX_ID = {"type": "string", "pattern": r"^[0-9a-f]{32}$"}
DECIMAL = {"type": "string", "maxLength": 64, "pattern": r"^[0-9]+(?:\.[0-9]+)?$"}
DECISION = {"category": string(120), "nature": NATURE, "participation": choices("DEFAULT", "INCLUDE", "EXCLUDE"),
            "exclusion_reason": string(256), "category_id": ID, "subcategory_id": ID,
            "subcategory": string(80), "investment": string(80), "note": string(256, 0),
            "provent": choices(*sorted(PROVENTS)), "asset": TICKER_SCHEMA,
            "principal_only": BOOL,"purpose_resolution":choices("PROVISIONAL","PROBABLE","CONFIRMED")}
BATCH = {"selection": array(SELECTION, 100, 1), "decision": obj(DECISION), "projection": PROJECTION, "replace": BOOL}
RULE_SCOPE = obj({**PERIOD, "currency": CURRENCY, "history": BOOL}, ("start", "end", "currency", "history"))
RETROACTIVE = {"id": string(80), "revision": REVISION, "scope": RULE_SCOPE, "projection": PROJECTION}
RULE_FIELDS = {"name": string(120), "description": string(400, 0), "priority": {"type": "integer", "minimum": 0, "maximum": 999},
               "enabled": BOOL, "prospective": BOOL,
               "conditions": obj({"connection_id": CONNECTION,
                                  "match": {**choices(*sorted(MATCH_MODES)),
                                            "description": "prefix ends at a word boundary. literal_prefix also accepts concatenated text."},
                                  "description": string(600), "account_id": string(200), "category": string(200),
                                  "aliases": array(string(120),10,1),
                                  "currency": CURRENCY, "min_amount": DECIMAL, "max_amount": DECIMAL,
                                  "operation": string(256), "connector_id": string(10), "counterparty": string(256),
                                  "optional_prefix": choices("entrada", "saida", "aplicacao", "resgate"),
                                  "product": choices("BANK", "CREDIT"),
                                  "direction": choices("incoming", "outgoing", "unknown")},
                                 ("connection_id", "match", "description")),
               "result": obj({**DECISION, "extract_asset": choices(True)}, ("nature",))}
RULE = obj(RULE_FIELDS, ("name", "description", "priority", "enabled", "conditions", "result"))
REFERENCE = array(string(200), 4, 2)
PROPOSAL = obj({"kind": choices(*sorted(LEGACY_LINK_KINDS)), "left": REFERENCE, "right": REFERENCE,
                "evidence": string(500), "currency": CURRENCY, "amount": DECIMAL,
                "components": obj({key: DECIMAL for key in BASIS_FIELDS}, BASIS_FIELDS)},
               ("kind", "left", "currency", "evidence"))
REVERSE = {"id": HEX_ID, "revision": choices(1), "reason": string(500)}
PROOF = {"confirmation_token": TOKEN, "digest": DIGEST, "confirmed": choices(True)}
FINANCIAL_PROOF = {**PROOF, "financial_digest": DIGEST}
HISTORY = obj({"before": ID})
BULK_SCOPE = obj({**PERIOD,"connection_id":CONNECTION,"account_id":string(200),
                  "product":choices("BANK","CREDIT"),"direction":choices("incoming","outgoing","unknown"),
                  "status":choices("POSTED","PENDING"),"currency":CURRENCY})
BULK_PAGE = {"offset":{"type":"integer","minimum":0,"maximum":MAX_MATCHES},
             "limit":{"type":"integer","minimum":1,"maximum":PAGE_LIMIT}}
BULK_READ = obj({"scope":BULK_SCOPE,"group":DIGEST,**BULK_PAGE,"order":choices("count","amount","confidence"),
                 "confidence":choices(*CONFIDENCE),"nature":NATURE})
BULK_REQUEST = obj({"scope":BULK_SCOPE,"groups":array(obj({"id":DIGEST,"decision":obj(DECISION)},("id",)),MAX_LIMIT),
                    "exclude":array(IDENTITY,MAX_LIMIT),"confidence":choices(*CONFIDENCE,"ALL"),
                    "category":string(120),"nature":NATURE,
                    "materiality":obj({"movement_max":DECIMAL,"group_max":DECIMAL,"total_max":DECIMAL},
                                      ("movement_max","group_max","total_max")),
                    "max_items":{"type":"integer","minimum":1,"maximum":MAX_LIMIT}},("groups",))
BULK_APPLY = obj({"request":BULK_REQUEST,"digest":DIGEST,"financial_digest":DIGEST,"confirmed":choices(True)},
                 ("request","digest","financial_digest","confirmed"))
BULK_RESULT = obj({"id":HEX_ID,**BULK_PAGE},("id",))
PURPOSE_REVIEW = obj({"scope":BULK_SCOPE,**BULK_PAGE,
                     "resolution":choices("PROVISIONAL","PROBABLE","LEGACY_GENERIC")})
CATEGORY_PATCH = obj({"patches":array(obj({**SELECTION["properties"],"category_id":ID,"subcategory_id":nullable(ID)},
                                          ("identity","event","category_id")),MAX_LIMIT,1)},("patches",))
CATEGORY_CONFIRM = obj({"request":CATEGORY_PATCH,**FINANCIAL_PROOF},("request",*FINANCIAL_PROOF))
OPERATIONAL_SUGGESTIONS = obj({**PERIOD,**BULK_PAGE,
    "kind":choices("OWN_TRANSFER","BILL_PAYMENT","REVERSAL"),
    "own_accounts":array(obj({"connection_id":CONNECTION,"account_id":string(200)},("connection_id","account_id")),100),
    "tolerance_days":{"type":"integer","minimum":0,"maximum":7}})


def _admin(app):
    return ClassificationAdmin(OpenFinanceService(app.settings, app.clock))


def _classification_read(action, *, query=False):
    def run(app, identity, arguments, request_id):
        payload = _admin(app).dispatch(action, {} if query else arguments,
                                       query_string(arguments) if query else {}, identity.client_id)
        return safe_output(app, payload)
    return run


def _subcategory(app, identity, arguments, request_id):
    return _admin(app).create_subcategory(arguments, identity.client_id, request_id)


def _save_rule(app, identity, arguments, request_id):
    key = arguments["idempotency_key"]
    body = {k: v for k, v in arguments.items() if k != "idempotency_key"}
    return _admin(app).save_rule_idempotent(body, identity.client_id, key, request_id)


def _classification_preview(kind):
    def run(app, identity, arguments, request_id):
        result = _admin(app).dispatch("batch_preview" if kind == "batch" else "financial_preview",
                                      arguments, {}, identity.client_id)
        digest = result["digest"] if kind == "batch" else result["direct"]["digest"]
        evidence = [digest, result.get("financial_digest")]
        proof = issue_confirmation(app, identity, kind, arguments, evidence)
        return {**safe_output(app, result), **proof, "digest": digest}
    return run


def _classification_confirm(kind):
    def run(app, identity, arguments, request_id):
        body = {k: v for k, v in arguments.items() if k != "confirmation_token"}
        request = {k: v for k, v in body.items() if k not in FINANCIAL_PROOF}
        evidence = [body["digest"], body.get("financial_digest")]
        check_confirmation(app, identity, kind, request, evidence, arguments["confirmation_token"])
        return _admin(app).dispatch("batch_apply" if kind == "batch" else "apply",
                                    body, {}, identity.client_id, scoped_replay=True)
    return run


def _undo_preview(app, identity, arguments, request_id):
    payload = _admin(app).preview_undo(arguments["id"])
    proof = issue_confirmation(app, identity, "undo", arguments, payload["digest"])
    return {**safe_output(app, payload), **proof}


def _bulk_handler(action, *, category_only=False):
    operation = "category_patch" if category_only else "bulk"
    domain = "bulk_category" if category_only else "bulk"

    def call(app,identity,arguments,request_id):
        if action=="preview":
            result = _admin(app).dispatch(domain+"_preview",arguments,{},identity.client_id)
            evidence = [result["digest"],result["financial_digest"]]
            proof = issue_confirmation(app,identity,operation,arguments,evidence)
            return {**safe_output(app,result),**proof,"digest":evidence[0],"financial_digest":evidence[1]}
        body = {key:value for key,value in arguments.items() if key!="confirmation_token"}
        evidence = [body["digest"],body["financial_digest"]]
        check_confirmation(app,identity,operation,body["request"],evidence,arguments["confirmation_token"])
        result = _admin(app).dispatch(domain+"_apply",body,{},identity.client_id)
        return safe_output(app,result)
    return call


CATEGORY_HANDLERS = {action:_bulk_handler(action,category_only=True) for action in ("preview","confirm")}


def _undo_confirm(app, identity, arguments, request_id):
    request = {"id": arguments["id"]}
    check_confirmation(app, identity, "undo", request, arguments["digest"], arguments["confirmation_token"])
    return _admin(app).undo_confirmed(request["id"], arguments["digest"], identity.client_id,
                                      arguments["idempotency_key"], request_id)


def _reconciliation_read(action, *, query=False):
    def run(app, identity, arguments, request_id):
        result, _ = reconcile(app, action, identity.client_id, {} if query else arguments,
                              query_string(arguments) if query else {})
        return safe_output(app, result)
    return run


def _reconciliation_preview(app, identity, arguments, request_id):
    result, _ = reconcile(app, "reconciliation_preview", identity.client_id, arguments["proposal"], {})
    output = safe_output(app, result)
    if result["valid"]:
        output.update(issue_confirmation(app, identity, "reconciliation", arguments, result["digest"]))
    return output


def _reconciliation_confirm(app, identity, arguments, request_id):
    request = {"proposal": arguments["proposal"]}
    check_confirmation(app, identity, "reconciliation", request, arguments["digest"], arguments["confirmation_token"])
    result, _ = reconcile(app, "reconciliation_confirm", identity.client_id,
                          {**request, "digest": arguments["digest"], "confirmed": True}, {}, scoped_replay=True)
    return result


def _reversal_preview(app, identity, arguments, request_id):
    with closing(app.db()) as db:
        row = db.execute("""SELECT kind,revision,state,left_ref,right_ref FROM finance_projection_link_events
                            WHERE link_id=? ORDER BY revision DESC LIMIT 1""", (arguments["id"],)).fetchone()
    if row is None:
        raise ManagementError("RESOURCE_NOT_FOUND", 404)
    if row["revision"] != arguments["revision"] or row["state"] != "CONFIRMED":
        raise ManagementError("PROJECTION_STALE", 409)
    import json
    before = {"kind": row["kind"], "revision": row["revision"], "state": row["state"],
              "left": json.loads(row["left_ref"]), "right": json.loads(row["right_ref"]) if row["right_ref"] else None}
    proof = issue_confirmation(app, identity, "reversal", arguments, row["revision"])
    return {**safe_output(app, {"id": arguments["id"], "before": before,
                               "proposed": {"state": "REVERSED", "revision": row["revision"] + 1}}), **proof}


def _reversal_confirm(app, identity, arguments, request_id):
    request = pick(arguments, REVERSE)
    check_confirmation(app, identity, "reversal", request, arguments["revision"], arguments["confirmation_token"])
    result, _ = reconcile(app, "reconciliation_reverse", identity.client_id,
                          {**request, "confirmed": True}, {}, scoped_replay=True)
    return result


def tool(name, scope, description, schema, execute, *, domain="classification", write=False,
         destructive=False, phase=None, canonical=None):
    return Tool(name, domain, scope, description, schema, execute, write, destructive, phase, canonical)


TOOLS = (
    tool("get_bulk_classification_groups", OPEN_FINANCE_READ,
         "Summarize OPEN Finance classification reviews. Supply group to expand only that group. Account and dates are optional.",
         BULK_READ,_classification_read("bulk_groups"),canonical="open_finance_classification_bulk_groups"),
    tool("get_bulk_classification_coverage", OPEN_FINANCE_READ,
         "Simulate coverage of current rules over pending observations. Returns matching and unused rules by count.",
         BULK_READ,_classification_read("bulk_coverage"),canonical="open_finance_classification_bulk_coverage"),
    tool("preview_bulk_classification", CLASSIFICATION_WRITE,
         "Preview one atomic historical batch across groups and categories. Empty groups selects high confidence by default. "
         "PENDING bank observations and previously confirmed decisions are protected. Preserve the original arguments.",
         BULK_REQUEST,_bulk_handler("preview"),phase="preview",canonical="open_finance_classification_bulk_preview"),
    tool("confirm_bulk_classification", CLASSIFICATION_WRITE,
         "Confirm the original bulk request with both digests and the preview token after user authorization.",
         obj({**BULK_APPLY["properties"],"confirmation_token":TOKEN},(*BULK_APPLY["required"],"confirmation_token")),
         _bulk_handler("confirm"),write=True,destructive=True,phase="confirm",canonical="open_finance_classification_bulk_apply"),
    tool("preview_category_patch",CLASSIFICATION_WRITE,
         "Preview explicit category and subcategory changes on confirmed posted observations.",
         CATEGORY_PATCH,CATEGORY_HANDLERS["preview"],phase="preview",canonical="classification_category_patch_preview"),
    tool("confirm_category_patch",CLASSIFICATION_WRITE,
         "Confirm the signed category-only patch. Read and reverse it with the existing classification batch tools.",
         CATEGORY_CONFIRM,CATEGORY_HANDLERS["confirm"],write=True,destructive=True,phase="confirm",
         canonical="classification_category_patch_confirm"),
    tool("get_bulk_classification_result", OPEN_FINANCE_READ,
         "Read the result of an atomic batch and its paginated individual classification and undo events.",
         BULK_RESULT,_classification_read("bulk_result"),canonical="open_finance_classification_bulk_result"),
    tool("list_classification_purpose_review",OPEN_FINANCE_READ,
         "Review provisional and generic purposes without changing the confirmed financial nature.",
         PURPOSE_REVIEW,_classification_read("bulk_purpose_review"),canonical="classification_bulk_purpose_review"),
    tool("get_classification_catalog", OPEN_FINANCE_READ, "Read current classifications, categories, subcategories and rule revisions.",
         obj(), _classification_read("catalog"), canonical="open_finance_classification_catalog"),
    tool("get_classification_audit", OPEN_FINANCE_READ, "Read classification events and recent rule and batch revisions.",
         HISTORY, _classification_read("audit", query=True), canonical="open_finance_classification_audit"),
    tool("create_subcategory", CATALOG_WRITE, "Create or recover a subcategory by its normalized name within the parent category.",
         obj({"category_id": ID, "name": string(80)}, ("category_id", "name")), _subcategory,
         write=True, canonical="open_finance_classification_subcategory"),
    tool("save_classification_rule", CLASSIFICATION_WRITE,
         "Create a custom rule with revision 0 and no ID. Edit by ID and expected revision. "
         "Prospective rules apply to new imports. Use a retroactive preview and confirmation for historical observations.",
         obj({"id": HEX_ID, "revision": {**REVISION, "minimum": 0}, "rule": RULE,
              "archived": choices(True), "idempotency_key": KEY}, ("revision", "rule", "idempotency_key")),
         _save_rule, write=True, canonical="open_finance_classification_rule"),
    tool("preview_classification_batch", CLASSIFICATION_WRITE,
         "Preview 1–100 selected movement decisions. Use one selection for an individual change. "
         "Supply projection for financial impact. Preserve the original arguments to confirm.",
         obj(BATCH, ("selection", "decision")), _classification_preview("batch"), phase="preview",
         canonical="open_finance_classification_batch_preview"),
    tool("confirm_classification_batch", CLASSIFICATION_WRITE,
         "Apply exactly the selected preview. Include financial_digest when the preview used projection.",
         obj({**BATCH, **FINANCIAL_PROOF}, ("selection", "decision", *PROOF)), _classification_confirm("batch"),
         write=True, destructive=True, phase="confirm", canonical="open_finance_classification_batch_apply"),
    tool("preview_classification_rule_history", CLASSIFICATION_WRITE, "Preview direct and adjusted impact of a custom rule.",
         obj(RETROACTIVE, ("id", "revision", "scope")), _classification_preview("rule_history"),
         phase="preview", canonical="open_finance_classification_financial_preview"),
    tool("confirm_classification_rule_history", CLASSIFICATION_WRITE, "Apply a custom rule on exactly the previewed historical scope.",
         obj({**RETROACTIVE, **FINANCIAL_PROOF}, ("id", "revision", "scope", *FINANCIAL_PROOF)),
         _classification_confirm("rule_history"), write=True, destructive=True, phase="confirm",
         canonical="open_finance_classification_apply"),
    tool("preview_classification_undo", CLASSIFICATION_WRITE, "Preview which classification events can be restored.",
         obj({"id": HEX_ID}, ("id",)), _undo_preview, phase="preview", canonical="ClassificationAdmin.preview_undo"),
    tool("confirm_classification_undo", CLASSIFICATION_WRITE, "Restore eligible classifications from a confirmed preview.",
         obj({"id": HEX_ID, **PROOF, "idempotency_key": KEY}, ("id", *PROOF, "idempotency_key")),
         _undo_confirm, write=True, destructive=True, phase="confirm", canonical="open_finance_classification_undo"),
    tool("list_reconciliation_links", OPEN_FINANCE_READ, "Read confirmed and reversed links and their revisions.",
         HISTORY, _reconciliation_read("reconciliation_links", query=True), domain="reconciliation",
         canonical="open_finance_reconciliation_links"),
    tool("find_reconciliation_candidates", OPEN_FINANCE_READ, "Find matching manual records for one imported transaction.",
         obj({"source": REFERENCE}, ("source",)), _reconciliation_read("reconciliation_candidates"),
         domain="reconciliation", canonical="open_finance_reconciliation_candidates"),
    tool("get_reconciliation_suggestions", OPEN_FINANCE_READ,
         "Review paginated bill payments, reversals, and OWN_TRANSFER between accounts explicitly declared to share a holder. "
         "Eligible proposals still require the regular reconciliation preview and confirmation.",
         OPERATIONAL_SUGGESTIONS,_reconciliation_read("reconciliation_suggestions"),domain="reconciliation",
         canonical="open_finance_reconciliation_suggestions"),
    tool("preview_reconciliation", RECONCILIATION_WRITE, "Preview one explicit link and validate available amounts and evidence.",
         obj({"proposal": PROPOSAL}, ("proposal",)), _reconciliation_preview, domain="reconciliation",
         phase="preview", canonical="open_finance_reconciliation_preview"),
    tool("confirm_reconciliation", RECONCILIATION_WRITE, "Confirm an eligible preview for exactly the original proposal.",
         obj({"proposal": PROPOSAL, **PROOF}, ("proposal", *PROOF)), _reconciliation_confirm,
         domain="reconciliation", write=True, destructive=True, phase="confirm", canonical="open_finance_reconciliation_confirm"),
    tool("preview_reconciliation_reversal", RECONCILIATION_WRITE, "Preview reversal of one confirmed link by ID and revision.",
         obj(REVERSE, tuple(REVERSE)), _reversal_preview, domain="reconciliation", phase="preview",
         canonical="finance_projection_link_events"),
    tool("confirm_reconciliation_reversal", RECONCILIATION_WRITE, "Reverse a link using its original preview and reason.",
         obj({**REVERSE, "confirmation_token": TOKEN, "confirmed": choices(True)},
             (*REVERSE, "confirmation_token", "confirmed")), _reversal_confirm, domain="reconciliation",
         write=True, destructive=True, phase="confirm", canonical="open_finance_reconciliation_reverse"),
)
