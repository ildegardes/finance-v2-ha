"""Preview-bound correction of the due date of a single recurring expense."""
from contextlib import closing
from datetime import date

from .authorization import MANAGEMENT_WRITE
from .domain.occurrence_due_date import confirm, preview
from .mcp_management_contract import DATE, DIGEST, ID, KEY, TOKEN, Tool, check_confirmation, choices, issue_confirmation, obj

PROPOSAL = {"expense_id":ID,"new_due_date":DATE,"reverse_event":ID,
            "new_purchase_date":DATE,"expected_amount_cents":ID}
CONFIRMATION = {"digest":DIGEST,"confirmation_token":TOKEN,"idempotency_key":KEY,"confirmed":choices(True)}
OPERATION = "occurrence_due_date"


def parameters(arguments):
    new_date = date.fromisoformat(arguments["new_due_date"]) if "new_due_date" in arguments else None
    purchase = date.fromisoformat(arguments["new_purchase_date"]) if "new_purchase_date" in arguments else None
    return {"expense_id":arguments["expense_id"],"new_due_date":new_date,"reverse_event":arguments.get("reverse_event"),
            "new_purchase_date":purchase,"expected_amount_cents":arguments.get("expected_amount_cents")}


def _preview(app,identity,arguments,request_id):
    with closing(app.db()) as db:
        db.execute("BEGIN")
        result = preview(db,**parameters(arguments))
    return {**result,**issue_confirmation(app,identity,OPERATION,arguments,result["digest"])}


def _confirm(app,identity,arguments,request_id):
    request = {key:value for key,value in arguments.items() if key in PROPOSAL}
    digest = arguments["digest"]
    check_confirmation(app,identity,OPERATION,request,digest,arguments["confirmation_token"])
    with closing(app.db()) as db:
        return confirm(db,**parameters(request),digest=digest,actor=identity.client_id,correlation_id=request_id,
                       clock=app.clock,key=arguments["idempotency_key"])


TOOLS = (
    Tool("preview_occurrence_due_date","recurrence",MANAGEMENT_WRITE,
         "Preview changing one recurring expense due date, or preview undo by reverse_event. "
         "For card expenses the date must identify an existing eligible invoice of the same card.",
         obj(PROPOSAL,("expense_id",)),_preview,phase="preview",canonical="occurrence_due_date.preview"),
    Tool("confirm_occurrence_due_date","recurrence",MANAGEMENT_WRITE,
         "Apply or reverse the original due-date preview with an explicit confirmation. Preserves the series.",
         obj({**PROPOSAL,**CONFIRMATION},("expense_id",*CONFIRMATION)),_confirm,True,True,
         phase="confirm",canonical="occurrence_due_date.confirm"),
)
