"""Scoped taxonomy plans for the MCP and owner REST session."""
from contextlib import closing

from . import finance_taxonomy as domain
from .authorization import CATALOG_WRITE, MANAGEMENT_READ
from .idempotency import IdempotencyConflict, canonical_payload_hash
from .mcp_management_contract import BOOL, DIGEST, ID, KEY, TOKEN, ManagementError, Tool
from .mcp_management_contract import _valid, array, check_confirmation, choices, issue_confirmation, obj, string
from .mcp_management_open_finance import safe_output
from .open_finance import SyncError

PREVIEW = obj({'kind':choices('category','subcategory'),'id':ID,'name':string(120),'active':BOOL,
               'display_order':{'type':'integer','minimum':0,'maximum':100000},'reverse_event':ID},('kind','id'))
CONFIRM = {'request':PREVIEW,'digest':DIGEST,'confirmation_token':TOKEN,'confirmed':choices(True),'idempotency_key':KEY}
SCHEMAS = {'list':obj({'offset':{'type':'integer','minimum':0,'maximum':10000},
                       'limit':{'type':'integer','minimum':1,'maximum':50}}),
           'preview':PREVIEW,'confirm':obj(CONFIRM,tuple(CONFIRM))}
OPERATION = 'taxonomy_update'
BATCH_PREVIEW = obj({
    'categories':array(obj({'name':string(80),'key':string(64)},('name','key')),domain.TAXONOMY_LIMIT),
    'subcategories':array(obj({'name':string(80),'category_id':ID,'parent_key':string(64)},('name',)),domain.TAXONOMY_LIMIT),
    'reverse_event':ID,
})
SCHEMAS.update(batch_preview=BATCH_PREVIEW,batch_confirm=obj({**CONFIRM,'request':BATCH_PREVIEW},tuple(CONFIRM)),
               batch_result=obj({'event':ID},('event',)))


def run(app, identity, body, action):
    operation = 'taxonomy_batch' if action.startswith('batch_') else OPERATION
    with closing(app.db()) as db:
        if action.endswith('confirm'):
            check_confirmation(app,identity,operation,body['request'],body['digest'],body['confirmation_token'])
            key = body['idempotency_key']
            correlation = 'taxonomy:'+canonical_payload_hash([identity.client_id,key])
            commit = domain.confirm_batch if action=='batch_confirm' else domain.confirm
            result = commit(db,body['request'],body['digest'],identity.client_id,app.clock,key,correlation)
        else:
            db.execute('BEGIN')
            if action=='batch_result':
                result = domain.batch_event(db,body['event'])
            else:
                read = {'list':domain.listing,'preview':domain.preview,'batch_preview':domain.preview_batch}[action]
                result = read(db,body)
            if action.endswith('preview') and result['confirmable']:
                result.update(issue_confirmation(app,identity,operation,body,result['digest']))
            if action=='preview':
                for key in ('before','after'):
                    result[key].pop('normalized_name',None)
            if action=='batch_preview':
                for item in result['items']:
                    item.pop('normalized_name',None)
    return safe_output(app,result)


def dispatch(app, action, identity, body, query):
    if identity.role!='UI' or identity.client_id!='UI:local' or not identity.csrf:
        raise SyncError('FORBIDDEN',403)
    if query or not _valid(body,SCHEMAS[action]):
        raise SyncError('CLASSIFICATION_INVALID',422)
    try:
        return run(app,identity,body,action),200
    except ManagementError as error:
        raise SyncError(error.code,error.status) from None
    except IdempotencyConflict:
        raise SyncError('IDEMPOTENCY_CONFLICT',409) from None


def _execute(action):
    def call(app,identity,arguments,request_id):
        return run(app,identity,arguments,action)
    return call


TOOLS = tuple(
    Tool(name,'catalog',scope,help,SCHEMAS[action],_execute(action),write=action.endswith('confirm'),
         destructive=action.endswith('confirm'),phase=phase,canonical='classification_taxonomy_'+action)
    for name,action,scope,phase,help in (
        ('list_finance_taxonomy','list',MANAGEMENT_READ,None,
         'List categories and subcategories by stable identifier, including inactive records.'),
        ('preview_finance_taxonomy_update','preview',CATALOG_WRITE,'preview',
         'Preview rename, archive, reactivation, display order or reversal of the latest taxonomy event.'),
        ('confirm_finance_taxonomy_update','confirm',CATALOG_WRITE,'confirm',
         'Confirm the exact taxonomy change while preserving category identifiers and historical references.'),
        ('preview_finance_taxonomy_batch','batch_preview',CATALOG_WRITE,'preview',
         'Preview up to 200 category creations and reuses, or archive unused items from an earlier batch.'),
        ('confirm_finance_taxonomy_batch','batch_confirm',CATALOG_WRITE,'confirm',
         'Confirm the original creation or archive plan with a signed preview and idempotency key.'),
        ('get_finance_taxonomy_batch','batch_result',MANAGEMENT_READ,None,
         'Read the individual audited taxonomy changes for a batch event.'),
    )
)
