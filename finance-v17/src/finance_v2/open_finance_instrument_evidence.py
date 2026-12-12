"""Owner-attested local/imported instrument identity, separate from monetary facts."""
from contextlib import closing
from hashlib import sha256
from uuid import uuid4

from .authorization import OPEN_FINANCE_READ, RECONCILIATION_WRITE
from .mcp_management_contract import (DATE, DIGEST, ID, KEY, TOKEN, ManagementError, Tool, _valid,
                                      check_confirmation, choices, issue_confirmation, obj, string)
from .open_finance import OpenFinanceService
from .open_finance_adjusted_sources import PROJECTION_SECONDS, _bounded, load_snapshot
from .open_finance_classification import encode
from .open_finance_query import read_view
from .open_finance_reconciliation import fields, invalid

CONTRACT = 'FINANCE-INSTRUMENT-EVIDENCE/1'
OPERATION = 'instrument_association'
PAYLOAD = obj({'action':choices('ATTEST','REVOKE'), 'instrument':choices('BANK','CREDIT'),
               'local_id':ID, 'connection_id':string(80), 'provider_ref':string(200),
               'valid_from':DATE, 'valid_to':DATE, 'owner_attested':choices(True),
               'association_id':string(32), 'evidence':string(240)}, ('action','evidence'))
CONFIRM = obj({'request':PAYLOAD, 'digest':DIGEST, 'confirmation_token':TOKEN,
               'confirmed':choices(True), 'idempotency_key':KEY},
              ('request','digest','confirmation_token','confirmed','idempotency_key'))
HISTORY = obj({'before':{'type':'integer','minimum':1,'maximum':2**63-1}})

ACTIVE = """SELECT e.* FROM finance_instrument_events e
            WHERE e.action='ATTEST' AND NOT EXISTS
              (SELECT 1 FROM finance_instrument_events r
               WHERE r.association_id=e.association_id AND r.action='REVOKE')"""


def active_associations(db):
    if db.execute('PRAGMA user_version').fetchone()[0]<23:
        return []
    return [dict(row) for row in _bounded(db,ACTIVE+' ORDER BY e.event_id')]


def candidate_binding(snapshot, local, observed):
    day = observed.original_date if observed.card else observed.date
    provider = observed.card or observed.account
    local_ref = local.card or local.account
    if not (local_ref and provider and day):
        return None
    return next((association for association in snapshot.instrument_associations.get((observed.connection,provider),())
                 if association['instrument']==('CREDIT' if observed.card else 'BANK')
                 and local_ref==f"local:{association['local_card_id'] or association['local_account_id']}"
                 and association['binding_hash']==snapshot.bindings.get(observed.connection)
                 and association['valid_from']<=day<=(association['valid_to'] or '9999-12-31')),None)


def _public(event):
    return {key:value for key,value in dict(event).items()
            if key not in ('binding_hash','request_digest','actor','operation_key')}


def _plan(db, app, request, deadline=None):
    action = request['action']
    if not request['evidence'].strip():
        invalid('ASSOCIATION_EVIDENCE_REQUIRED')
    if action=='REVOKE':
        fields(request,('action','association_id','evidence'))
        entry = db.execute(ACTIVE+' AND e.association_id=?',(request['association_id'],)).fetchone()
        if not entry:
            invalid('ASSOCIATION_NOT_ACTIVE',409)
        event = _public(entry)
        event.update(action='REVOKE',evidence=request['evidence'].strip(),binding_hash=entry['binding_hash'])
        return event
    fields(request,('action','instrument','local_id','connection_id','provider_ref','valid_from','owner_attested','evidence'),
           ('valid_to',))
    if request['owner_attested'] is not True or not request['evidence'].strip():
        invalid('ASSOCIATION_ATTESTATION_REQUIRED')
    start,end = request['valid_from'],request.get('valid_to')
    if end and end<start:
        invalid('ASSOCIATION_INVALID_PERIOD')
    instrument,local_id = request['instrument'],request['local_id']
    table = 'cards' if instrument=='CREDIT' else 'accounts'
    if not db.execute(f'SELECT id FROM {table} WHERE id=? AND active=1',(local_id,)).fetchone():
        invalid('ASSOCIATION_LOCAL_INSTRUMENT_UNAVAILABLE',409)
    snapshot = load_snapshot(db,app.settings,app.clock.today(),deadline)
    cid,provider = request['connection_id'],request['provider_ref']
    connection = snapshot.connections.get(cid)
    if (not connection or not connection.enabled or connection.historical
        or snapshot.account_products.get((cid,provider))!=instrument):
        invalid('ASSOCIATION_PROVIDER_INSTRUMENT_UNAVAILABLE',409)
    conflict = db.execute(ACTIVE+""" AND e.connection_id=? AND e.provider_ref=?
        AND e.valid_from<=? AND coalesce(e.valid_to,'9999-12-31')>=? LIMIT 1""",
        (cid,provider,end or '9999-12-31',start)).fetchone()
    if conflict:
        invalid('ASSOCIATION_OVERLAPPING_EVIDENCE',409)
    return {'action':action,'instrument':instrument,'local_account_id':local_id if instrument=='BANK' else None,
            'local_card_id':local_id if instrument=='CREDIT' else None,'connection_id':cid,'provider_ref':provider,
            'binding_hash':snapshot.bindings.get(cid),'valid_from':start,'valid_to':end,'evidence':request['evidence'].strip()}


def _private_output(app, result):
    from .mcp_management_open_finance import safe_output
    return safe_output(app,result)


def _digest(event):
    return sha256(encode(event).encode()).hexdigest()


def _preview(app, identity, request, request_id):
    with closing(app.db()) as db, read_view(db,seconds=PROJECTION_SECONDS) as deadline:
        event = _plan(db,app,request,deadline)
    digest = _digest(event)
    return _private_output(app,{'contract':CONTRACT,'proposal':_public(event),'digest':digest,
                                **issue_confirmation(app,identity,OPERATION,request,[digest])})


def _confirm(app, identity, arguments, request_id):
    request = arguments['request']
    digest = arguments['digest']
    check_confirmation(app,identity,OPERATION,request,[digest],arguments['confirmation_token'])
    request_digest = _digest([digest,request])
    actor,key = identity.client_id,arguments['idempotency_key']
    service = OpenFinanceService(app.settings,app.clock)
    def replay(db):
        previous = db.execute('SELECT * FROM finance_instrument_events WHERE actor=? AND operation_key=?',
                              (actor,key)).fetchone()
        if previous and request_digest!=previous['request_digest']:
            invalid('ASSOCIATION_IDEMPOTENCY_CONFLICT',409)
        return previous

    with closing(app.db()) as db:
        version = db.execute('PRAGMA data_version').fetchone()[0]
        with read_view(db,seconds=PROJECTION_SECONDS) as deadline:
            inserted = replay(db)
            if inserted:
                return _private_output(app,{'contract':CONTRACT,'event':_public(inserted),'replayed':True})
            event = _plan(db,app,request,deadline)
            if _digest(event)!=digest:
                invalid('CONFIRMATION_STALE',409)
        db.execute('PRAGMA query_only=OFF')
        with service._write(db):
            inserted = replay(db)
            if inserted:
                return _private_output(app,{'contract':CONTRACT,'event':_public(inserted),'replayed':True})
            if db.execute('PRAGMA data_version').fetchone()[0]!=version:
                invalid('CONFIRMATION_STALE',409)
            association = event.get('association_id') or uuid4().hex
            _,stamp = service._time()
            keys = ('action','instrument','local_account_id','local_card_id','connection_id','provider_ref','binding_hash',
                    'valid_from','valid_to','evidence')
            inserted = db.execute("""INSERT INTO finance_instrument_events
                (association_id,action,instrument,local_account_id,local_card_id,connection_id,provider_ref,binding_hash,
                 valid_from,valid_to,evidence,actor,operation_key,request_digest,recorded_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) RETURNING *""",
                (association,*(event[key] for key in keys),actor,key,request_digest,stamp)).fetchone()
    return _private_output(app,{'contract':CONTRACT,'event':_public(inserted),'replayed':False})


def _history(app, identity, arguments, request_id):
    with closing(app.db()) as db, read_view(db,seconds=PROJECTION_SECONDS):
        entries = db.execute('SELECT * FROM finance_instrument_events WHERE event_id<? ORDER BY event_id DESC LIMIT 51',
                             (arguments.get('before',2**63-1),)).fetchall()
    return _private_output(app,{'contract':CONTRACT,'items':[_public(row) for row in entries[:50]],
                                'before':entries[49]['event_id'] if len(entries)>50 else None})


SCHEMAS = {'history':HISTORY,'preview':PAYLOAD,'confirm':CONFIRM}
HANDLERS = {'history':_history,'preview':_preview,'confirm':_confirm}


def dispatch(app, action, identity, body, query, request_id):
    if identity.role!='UI' or identity.client_id!='UI:local' or action!='history' and not identity.csrf:
        invalid('FORBIDDEN',403)
    if action=='history':
        if body or set(query)-{'before'}:
            invalid()
        try:
            body = {'before':int(query['before'][0])} if 'before' in query else {}
        except (TypeError,ValueError):
            invalid()
    elif query:
        invalid()
    if not _valid(body,SCHEMAS[action]):
        invalid()
    try:
        return HANDLERS[action](app,identity,body,request_id),200
    except ManagementError as error:
        invalid(error.code,error.status)


TOOLS = (
    Tool('list_instrument_evidence','reconciliation',OPEN_FINANCE_READ,'Read instrument identity history.',HISTORY,_history),
    Tool('preview_instrument_evidence','reconciliation',RECONCILIATION_WRITE,'Review an instrument association or revocation.',
         PAYLOAD,_preview,phase='preview'),
    Tool('confirm_instrument_evidence','reconciliation',RECONCILIATION_WRITE,
         'Record an owner-attested instrument association or revocation after an authorized preview.',
         CONFIRM,_confirm,write=True,destructive=True,phase='confirm'),
)
