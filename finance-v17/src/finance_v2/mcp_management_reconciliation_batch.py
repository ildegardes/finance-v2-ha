"""One contract for MCP and authenticated browser reconciliation batches."""
from contextlib import closing

from . import finance_batch_audit as audit
from . import open_finance_bulk_reconciliation as domain
from .authorization import OPEN_FINANCE_READ, RECONCILIATION_WRITE
from .mcp_management_classification import DECIMAL, HEX_ID, OPERATIONAL_SUGGESTIONS, PROPOSAL
from .mcp_management_contract import CURRENCY, DATE, DIGEST, KEY, TOKEN, ManagementError, Tool, _valid, array, choices, obj, string
from .mcp_management_contract import check_confirmation, issue_confirmation
from .mcp_management_open_finance import safe_output
from .open_finance import SyncError
from .open_finance_reconciliation import LINK_KINDS

INDEX = {"type":"integer","minimum":0,"maximum":domain.LIMIT-1}
SCOPE = obj({"start":DATE,"end":DATE})
CHARGE = obj({'amount':DECIMAL,'currency':CURRENCY},('amount','currency'))
BATCH_PROPOSAL = obj({**PROPOSAL['properties'],'kind':choices(*sorted(LINK_KINDS)),
                      'destination_amount':DECIMAL,'destination_currency':CURRENCY,
                      'owner_attested':{'type':'boolean'},'intermediary':string(120),
                      'card_credit':PROPOSAL['properties']['left'],'identified_fees':CHARGE,
                      'identified_taxes':CHARGE,'external_card':obj({'label':string(80),'due_date':DATE,
                          'date_basis':choices('STATEMENT','ESTIMATED')})},PROPOSAL['required'])
PREVIEW = obj({"proposals":array(BATCH_PROPOSAL,domain.LIMIT,1),"selection":array(INDEX,domain.LIMIT,1),
               "scope":SCOPE,"detail_offset":INDEX},("proposals",))
UNDO = obj({"ids":array(HEX_ID,domain.LIMIT,1),"reason":string(500),"scope":SCOPE,"detail_offset":INDEX},("ids","reason"))
RESULT = obj({"id":HEX_ID,"idempotency_key":KEY,"offset":{"type":"integer","minimum":0,"maximum":10000},
              "limit":{"type":"integer","minimum":1,"maximum":50}})


def _confirm_schema(request):
    proof = {"request":request,"digest":DIGEST,"financial_digest":DIGEST,"confirmation_token":TOKEN,
             "confirmed":choices(True),"idempotency_key":KEY}
    return obj(proof,tuple(proof))


GROUPS = obj({**OPERATIONAL_SUGGESTIONS['properties'],"own_cards":OPERATIONAL_SUGGESTIONS['properties']['own_accounts'],
              "small_credit":obj({"currency":CURRENCY,"maximum":DECIMAL},("currency","maximum")),
              "order":choices("date","amount","status"),
              "kind":choices("OWN_TRANSFER","BILL_PAYMENT","REVERSAL","SALARY_PORTABILITY")})
EVIDENCE_PROPOSAL = obj({
    **BATCH_PROPOSAL['properties'], 'kind':choices('MANUAL_IMPORT'),
    'manual_evidence':obj({'recorded_amount':DECIMAL, 'statement_reference':string(120),
                           'account_verified':choices(True)}, ('recorded_amount','statement_reference','account_verified')),
}, (*BATCH_PROPOSAL['required'], 'manual_evidence'))
EVIDENCE_PREVIEW = obj({**PREVIEW['properties'], 'proposals':array(EVIDENCE_PROPOSAL,domain.LIMIT,1)}, ('proposals',))
SCHEMAS = {"evidence_preview":EVIDENCE_PREVIEW,"evidence_confirm":_confirm_schema(EVIDENCE_PREVIEW),
           "groups":GROUPS,"preview":PREVIEW,"confirm":_confirm_schema(PREVIEW),
           "result":RESULT,"undo_preview":UNDO,"undo_confirm":_confirm_schema(UNDO)}


def run(app,identity,arguments,action):
    undo = action.startswith('undo_')
    operation = 'reconciliation_manual_evidence' if action.startswith('evidence_') else (
        'bulk_reconciliation_undo' if undo else 'bulk_reconciliation')
    if action=='groups':
        result = domain.groups(app,arguments)
    elif action=='result':
        with closing(app.db()) as db:
            db.execute('BEGIN')
            result = audit.result(db,arguments,identity.client_id,domain.OPERATIONS)
    elif action.endswith('preview'):
        result = domain.preview(app,arguments,undo)
        if result['confirmable']:
            evidence = [result['digest'],result['financial_digest']]
            result.update(issue_confirmation(app,identity,operation,arguments,evidence))
    else:
        evidence = [arguments['digest'],arguments['financial_digest']]
        check_confirmation(app,identity,operation,arguments['request'],evidence,arguments['confirmation_token'])
        body = {key:value for key,value in arguments.items() if key!='confirmation_token'}
        result = domain.confirm(app,body,identity.client_id,undo)
    return safe_output(app,result)


def dispatch(app,action,identity,body,query):
    if identity.role!='UI' or identity.client_id!='UI:local' or not identity.csrf:
        raise SyncError('FORBIDDEN',403)
    if action not in SCHEMAS or query or not _valid(body,SCHEMAS[action]):
        raise SyncError('PROJECTION_INVALID',422)
    try:
        return run(app,identity,body,action),200
    except ManagementError as error:
        raise SyncError(error.code,error.status) from None


def _handler(action):
    def execute(app,identity,arguments,request_id):
        return run(app,identity,arguments,action)
    return execute


TOOLS = tuple(
    Tool(name,'reconciliation',scope,help,SCHEMAS[action],_handler(action),write=action.endswith('confirm'),
         destructive=action.endswith('confirm'),phase=phase,canonical='reconciliation_bulk_'+action)
    for name,action,scope,phase,help in (
        ('preview_reconciliation_evidence','evidence_preview',RECONCILIATION_WRITE,'preview',
         'Preview a proven manual and imported event with verified account and original amount. Report the discrepancy without modifying the local record.'),
        ('confirm_reconciliation_evidence','evidence_confirm',RECONCILIATION_WRITE,'confirm',
         'Apply the reviewed manual/import batch with an authenticated preview and explicit owner confirmation. Use bulk undo to reverse.'),
        ('get_bulk_reconciliation_groups','groups',OPEN_FINANCE_READ,None,'Review candidate links. Results are paginated.'),
        ('preview_bulk_reconciliation','preview',RECONCILIATION_WRITE,'preview',
         'Preview an ordered selection of reconciliation proposals and its financial impact. A rejected selected proposal prevents confirmation.'),
        ('confirm_bulk_reconciliation','confirm',RECONCILIATION_WRITE,'confirm',
         'Confirm the original batch selection using the received digests and temporary token after explicit user authorization.'),
        ('get_bulk_reconciliation_result','result',OPEN_FINANCE_READ,None,
         'Read a batch and its paginated audit by id, or find whether a request was committed using your idempotency key.'),
        ('preview_bulk_reconciliation_undo','undo_preview',RECONCILIATION_WRITE,'preview',
         'Preview reversal of one or more active links and the resulting adjusted projection.'),
        ('confirm_bulk_reconciliation_undo','undo_confirm',RECONCILIATION_WRITE,'confirm',
         'Reverse precisely the links included in the confirmed preview. Audited link events remain available.'),
    )
)
