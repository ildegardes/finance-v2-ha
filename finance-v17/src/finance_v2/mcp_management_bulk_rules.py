"""Scoped contracts for prospective rule batches."""
from contextlib import closing

from . import finance_batch_audit as audit
from . import open_finance_bulk_rules as domain
from .authorization import CLASSIFICATION_WRITE, OPEN_FINANCE_READ
from .mcp_management_classification import HEX_ID, REVISION, RULE
from .open_finance_classification import COMMERCIAL_CONDITIONS
from .mcp_management_contract import DIGEST, KEY, TOKEN, ManagementError, Tool, _valid, array, choices, obj
from .mcp_management_contract import check_confirmation, issue_confirmation
from .mcp_management_open_finance import safe_output
from .mcp_management_reconciliation_batch import RESULT
from .open_finance import SyncError

ENTRY = obj({'id':HEX_ID,'revision':{**REVISION,'minimum':0},'rule':RULE},('revision','rule'))
PREVIEW = obj({'rules':array(ENTRY,domain.MAX_BATCH,1)},('rules',))
UNDO = obj({'id':HEX_ID},('id',))


def _schema(request):
    fields = {'request':request,'digest':DIGEST,'confirmation_token':TOKEN,'idempotency_key':KEY,
              'confirmed':choices(True)}
    return obj(fields,tuple(fields))


COMMERCIAL_RULE = {**RULE, 'properties':{**RULE['properties'], 'conditions':{
    **RULE['properties']['conditions'], 'properties':{**RULE['properties']['conditions']['properties'],
        **{name:{'type':'string','pattern':pattern} for name,pattern in COMMERCIAL_CONDITIONS.items()}}}}}
COMMERCIAL_ENTRY = obj({**ENTRY['properties'],'rule':COMMERCIAL_RULE},('revision','rule'))
COMMERCIAL_PREVIEW = obj({'rules':array(COMMERCIAL_ENTRY,domain.MAX_BATCH,1)},('rules',))
SCHEMAS = {'commercial_preview':COMMERCIAL_PREVIEW,'commercial_confirm':_schema(COMMERCIAL_PREVIEW),
           'preview':PREVIEW,'confirm':_schema(PREVIEW),'result':RESULT,
           'undo_preview':UNDO,'undo_confirm':_schema(UNDO)}


def run(app,identity,body,action):
    undo = action.startswith('undo_')
    op = ('bulk_classification_rules_undo' if undo else 'bulk_classification_rules_commercial'
          if action.startswith('commercial_') else 'bulk_classification_rules')
    if action.startswith('commercial_'):
        request = body if action=='commercial_preview' else body['request']
        if any(not (item['rule']['conditions'].keys() & COMMERCIAL_CONDITIONS.keys()) for item in request['rules']):
            raise SyncError('COMMERCIAL_EVIDENCE_CONDITION_REQUIRED',422)
    if action=='result':
        with closing(app.db()) as db:
            db.execute('BEGIN')
            response = audit.result(db,body,identity.client_id,domain.OPERATIONS)
    elif action.endswith('preview'):
        response = domain.preview(app,body,undo,identity.client_id)
        if response['confirmable']:
            response.update(issue_confirmation(app,identity,op,body,response['digest']))
    else:
        check_confirmation(app,identity,op,body['request'],body['digest'],body['confirmation_token'])
        proposal = {key:value for key,value in body.items() if key!='confirmation_token'}
        response = domain.confirm(app,proposal,identity.client_id,undo)
    return safe_output(app,response)


def dispatch(app,action,identity,body,query):
    if identity.role!='UI' or identity.client_id!='UI:local' or not identity.csrf:
        raise SyncError('FORBIDDEN',403)
    if action not in SCHEMAS or query or not _valid(body,SCHEMAS[action]):
        raise SyncError('CLASSIFICATION_INVALID',422)
    try:
        return run(app,identity,body,action),200
    except ManagementError as error:
        raise SyncError(error.code,error.status) from None


def _execute(action):
    def call(app,identity,arguments,request_id):
        return run(app,identity,arguments,action)
    return call


TOOLS = tuple(
    Tool(name,'classification',scope,help,SCHEMAS[action],_execute(action),write=action.endswith('confirm'),
         destructive=action.endswith('confirm'),phase=phase,canonical='classification_bulk_rules_'+action)
    for name,action,scope,phase,help in (
        ('preview_commercial_classification_rules','commercial_preview',CLASSIFICATION_WRITE,'preview',
         'Review prospective rules conditioned on observed commercial evidence.'),
        ('confirm_commercial_classification_rules','commercial_confirm',CLASSIFICATION_WRITE,'confirm',
         'Apply the exact authorized commercial rule revisions with a signed preview.'),
        ('preview_bulk_classification_rules','preview',CLASSIFICATION_WRITE,'preview',
         'Preview up to 50 prospective rules and observed overlaps. Historical records are left unchanged.'),
        ('confirm_bulk_classification_rules','confirm',CLASSIFICATION_WRITE,'confirm',
         'Save the exact approved rule revisions atomically after explicit confirmation.'),
        ('get_bulk_classification_rules_result','result',OPEN_FINANCE_READ,None,
         'Read an audited rule operation by batch ID or your request key.'),
        ('preview_bulk_classification_rules_undo','undo_preview',CLASSIFICATION_WRITE,'preview',
         'Preview restoring earlier revisions or disabling rules created by a rule batch.'),
        ('confirm_bulk_classification_rules_undo','undo_confirm',CLASSIFICATION_WRITE,'confirm',
         'Confirm prospective reversal of the reviewed batch while preserving history.'),
    )
)
