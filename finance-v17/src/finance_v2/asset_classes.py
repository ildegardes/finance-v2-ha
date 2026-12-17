"""Current economic classification overlay. Imported facts are immutable."""
from collections import defaultdict
from decimal import Decimal, localcontext
from contextlib import closing
from hashlib import sha256
import json
from uuid import uuid4

from .authorization import CLASSIFICATION_WRITE, OPEN_FINANCE_READ
from .mcp_management_contract import (DIGEST, KEY, TOKEN, ManagementError, Tool, _valid,
    array, check_confirmation, choices, issue_confirmation, obj, string)
from .open_finance import OpenFinanceService
from .open_finance_query import read_view
from .portfolio_values import asset_class

CONTRACT = 'FINANCE-ASSET-CLASS/1'
FIELDS = 'provider ticker kind subtype exchange country market isin'.split()
ITEM = obj({'asset_key': DIGEST, 'target': choices('STOCK','BR_STOCK','REIT','FII','ETF','BDR','RESET')},
           ('asset_key','target'))
REQUEST = obj({'items':array(ITEM,100,1),'reverse_batch':string(32,32),'evidence':string(240,3),
               'snapshot':DIGEST}, ('snapshot','evidence'))
SCHEMAS = {
    'audit':obj({'snapshot':DIGEST,'page':{'type':'integer','minimum':1,'maximum':100000},
                 'batch_id':string(32,32),'idempotency_key':KEY}),
    'preview':REQUEST,
    'confirm':obj({'request':REQUEST,'confirmation_token':TOKEN,'digest':DIGEST,
                   'confirmed':choices(True),'idempotency_key':KEY},
                  ('request','confirmation_token','digest','confirmed','idempotency_key'))}


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',',':'), default=str)


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def annotate(db, rows):
    if not rows:
        return
    latest = {key:(rev,target) for key,rev,target in db.execute(
        """SELECT asset_key,revision,override_class FROM finance_asset_events
           JOIN (SELECT asset_key,max(revision) revision FROM finance_asset_events GROUP BY asset_key)
           USING(asset_key,revision)""")}
    for row in rows:
        key = digest([row.get(k) for k in FIELDS+['instrument_id']])
        revision,target = latest.get(key,(0,None))
        raw='PLUGGY:EQUITY' if row.get('provider')=='PLUGGY' and row.get('kind')=='EQUITY' else asset_class(row)
        row.update(asset_key=key, provider_asset_class=raw, class_revision=revision,
                   override_class=target, class_source='OWNER' if target else 'PROVIDER')


def inventory(db, settings):
    from .open_finance_wealth import _pluggy, _snaptrade
    rows = _pluggy(db,settings,False)[0]+_snaptrade(db,False,settings)[0]
    assets = {}
    for row in rows:
        key = row['asset_key']
        item = assets.setdefault(key, {k:row.get(k) for k in FIELDS+[
            'asset_key','provider_asset_class','class_source','class_revision','override_class']})
        item['asset_class'] = asset_class(row)
        item.setdefault('positions',[]).append({k:str(row[k]) if row.get(k) is not None else None
            for k in ('currency','units','market_value','price','reference_at')})
        item['review'] = bool(item.get('review') or not row.get('ticker') or not row.get('instrument_id')
                              or row.get('market_value') is None or Decimal(row['market_value'])<=0
                              or not row.get('currency'))
    for item in assets.values():
        item['positions'].sort(key=encode)
        item['confidence'] = ('OWNER_ATTESTED' if item['override_class'] else
                              'REVIEW' if item['review'] or item['asset_class'] in ('OTHER','UNKNOWN','EQUITY_UNCLASSIFIED')
                              else 'PROVIDER')
        item['classification_basis'] = 'CURRENT'
    return assets


def batch(db, actor, args):
    if 'batch_id' in args:
        row = db.execute('SELECT * FROM finance_asset_batches WHERE batch_id=? AND actor=?',
                         (args['batch_id'],actor)).fetchone()
    else:
        row = db.execute('SELECT * FROM finance_asset_batches WHERE operation_key=? AND actor=?',
                         (args['idempotency_key'],actor)).fetchone()
    if row:
        return {**dict(row),'proposal':json.loads(row['proposal'])}


def totals(changes, field):
    groups = defaultdict(lambda: [0, Decimal(0), 0])
    with localcontext() as ctx:
        ctx.prec = 96
        for row in changes:
            for position in row['positions']:
                group = groups[(position['currency'] or 'UNKNOWN',row[field])]
                group[0] += 1
                if position['market_value'] is not None:
                    group[1] += Decimal(position['market_value'])
                else:
                    group[2] += 1
    return [dict(currency=currency,asset_class=kind,count=n,value=format(value,'f'),missing=missing)
            for (currency,kind),(n,value,missing) in sorted(groups.items())]


def plan(db, actor, assets, request):
    if digest(assets)!=request['snapshot']:
        raise ManagementError('SNAPSHOT_STALE',409)
    if ('items' in request)==('reverse_batch' in request) or not request['evidence'].strip():
        raise ManagementError('INVALID_SELECTION')
    reverse = request.get('reverse_batch')
    if reverse:
        original = batch(db,actor,{'batch_id':reverse})
        if not original:
            raise ManagementError('UNKNOWN_BATCH',404)
        items = [{'asset_key':x['asset_key'],'target':x['override_class'],'expected':x['class_revision']+1}
                 for x in original['proposal']['changes']]
    else:
        items = request['items']
    changes = []
    seen = set()
    for item in items:
        key = item['asset_key']
        row = assets.get(key)
        if not row or key in seen or (reverse and row['class_revision']!=item['expected']):
            raise ManagementError('ASSET_CONFLICT',409)
        seen.add(key)
        target = None if item['target']=='RESET' else item['target']
        if target==row['override_class']:
            raise ManagementError('UNCHANGED_CLASS')
        if not reverse and target:
            allowed = {'FII','BR_STOCK','BDR','ETF'} if row['provider']=='PLUGGY' else {'STOCK','REIT','ETF'}
            if (row.get('subtype') in ('UNIT','RIGHT','SUBSCRIPTION_RIGHT','ETF','ETF_FUND')
                or row['review'] or target not in allowed or row['provider_asset_class'] not in
                ('STOCK','OTHER','PLUGGY:EQUITY','REIT','ETF') or
                str(row['kind']).lower() not in ('stock','adr','equity','reit','etf') or
                (row['provider_asset_class']=='ETF' and target!='ETF')):
                raise ManagementError('REVIEW_REQUIRED')
        changes.append({**row,'target':target,'after':target or row['provider_asset_class']})
    return {'contract':CONTRACT,'changes':changes,
            'before_totals':totals(changes,'asset_class'),'after_totals':totals(changes,'after'),
            'reverse_batch':reverse,'evidence':request['evidence']}


def output(app, data):
    from .mcp_management_open_finance import safe_output
    return safe_output(app,{'contract':CONTRACT,**data})


def audit(app, identity, args, request_id):
    with closing(app.db()) as db, read_view(db):
        if 'batch_id' in args or 'idempotency_key' in args:
            if len(args)!=1:
                raise ManagementError('INVALID_SELECTION')
            result = batch(db,identity.client_id,args)
            if not result:
                raise ManagementError('UNKNOWN_BATCH',404)
            return output(app,result)
        assets = inventory(db,app.settings)
        token = digest(assets)
        page = args.get('page',1)
        if args.get('snapshot') not in (token,None) or page>1 and not args.get('snapshot'):
            raise ManagementError('SNAPSHOT_STALE',409)
        keys = sorted(assets)[(page-1)*50:page*50]
        return output(app,{'snapshot':token,'total':len(assets),'page':page,'items':[assets[k] for k in keys]})


def preview(app, identity, args, request_id):
    with closing(app.db()) as db, read_view(db):
        proposal = plan(db,identity.client_id,inventory(db,app.settings),args)
    token = digest(proposal)
    return output(app,{'proposal':proposal,'digest':token,
                       **issue_confirmation(app,identity,CONTRACT,args,[token])})


def confirm(app, identity, args, request_id):
    request,token = args['request'],args['digest']
    check_confirmation(app,identity,CONTRACT,request,[token],args['confirmation_token'])
    actor = identity.client_id
    fingerprint = digest([request,token])
    service = OpenFinanceService(app.settings,app.clock)
    with closing(app.db()) as db, service._write(db):
        prior = batch(db,actor,args)
        if prior:
            if prior['fingerprint']!=fingerprint:
                raise ManagementError('IDEMPOTENCY_CONFLICT',409)
            return output(app,{'batch_id':prior['batch_id'],'replayed':True})
        proposal = plan(db,actor,inventory(db,app.settings),request)
        if digest(proposal)!=token:
            raise ManagementError('CONFIRMATION_STALE',409)
        uid = uuid4().hex
        db.execute("""INSERT INTO finance_asset_batches(batch_id,actor,operation_key,fingerprint,proposal)
                      VALUES(?,?,?,?,?)""",(uid,actor,args['idempotency_key'],fingerprint,encode(proposal)))
        db.executemany('INSERT INTO finance_asset_events VALUES(?,?,?,?)',
            [(x['asset_key'],x['class_revision']+1,uid,x['target']) for x in proposal['changes']])
    return output(app,{'batch_id':uid,'replayed':False})


HANDLERS = {'audit':audit,'preview':preview,'confirm':confirm}


def dispatch(app, action, identity, body, query, request_id):
    from .open_finance_reconciliation import invalid
    if identity.role!='UI' or identity.client_id!='UI:local' or not identity.csrf:
        invalid('FORBIDDEN',403)
    if query or not _valid(body,SCHEMAS[action]):
        invalid()
    try:
        return HANDLERS[action](app,identity,body,request_id),200
    except ManagementError as error:
        invalid(error.code,error.status)


TOOLS = (
    Tool('audit_asset_classification','investment',OPEN_FINANCE_READ,
         'Read current instrument classes, snapshot pages of 50 or own batch.',SCHEMAS['audit'],audit),
    Tool('preview_asset_classification_batch','investment',CLASSIFICATION_WRITE,
         'Preview explicit asset overrides or reverse_batch with evidence.',REQUEST,preview,phase='preview'),
    Tool('confirm_asset_classification_batch','investment',CLASSIFICATION_WRITE,
         'Commit owner-authorized classification preview only.',SCHEMAS['confirm'],confirm,
         write=True,destructive=True,phase='confirm'))
