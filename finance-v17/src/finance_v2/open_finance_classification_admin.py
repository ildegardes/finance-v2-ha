"""Owner-authorized rule management and reversible classification operations."""
from collections import Counter, defaultdict
from decimal import Decimal, localcontext
from contextlib import closing
from hashlib import sha256
import json
import sqlite3
import time
from uuid import uuid4

from .domain.support import audit_event
from .idempotency import IdempotencyStore, canonical_payload_hash
from .open_finance import OpenFinanceService, SyncError
from .open_finance_classification import (
    Classifier, Facts, NATURES, PROVENTS, custom_decision, encode, invalid, matches,
    TICKER_PATTERN, bank_name, classification_contract, connector_evidence, native_catalog, normalize,
    policy_cutoff, preserves_fixed_income, result_definition, rule_definition, string,
)
from .open_finance_query import civil, read_view
from .open_finance_registry import connection_views

MAX_RULES = 120
MAX_REVISIONS = 2500
MAX_MATCHES = 30000
NATIVES = {rule['id']:rule for rule in native_catalog()}
SEEDS = (
    ('tesouro','COR ITAUCOR COMPRA TD','outgoing','APPLICATION','Aportes','Tesouro Direto','saida'),
    ('liquidacao','COR ITAUCOR LIQUIDACAO','outgoing','APPLICATION','Aportes','Renda variável','saida'),
    ('b3','COR OPERACOES B3','outgoing','APPLICATION','Aportes','Renda variável','saida'),
    ('aplicacao','APL APLIC AUT MAIS','outgoing','AUTOMATIC_APPLICATION','Aplicação automática',None,'aplicacao'),
    ('resgate','RES APLIC AUT MAIS','incoming','AUTOMATIC_REDEMPTION','Resgate automático',None,'resgate'),
    ('rendimentos','COR RENDIMENTO','incoming','INVESTMENT_INCOME','Proventos','Rendimentos','entrada'),
    ('dividendos','COR DIVIDENDOS','incoming','INVESTMENT_INCOME','Proventos','Dividendos','entrada'),
    ('jcp','COR JSCP','incoming','INVESTMENT_INCOME','Proventos','JCP','entrada'),
)
RESULT_INPUT = {'category','nature','review','participation','exclusion_reason','category_id','subcategory_id',
                'subcategory','investment','note','provent','asset','principal_only','purpose_resolution'}


def _present_movement(db,key):
    return db.execute("""SELECT t.connection_id,t.parent_id,t.external_id,t.payload_json,t.payload_hash,t.last_run_id,
            coalesce(s.sequence,0) AS first_sequence,json_extract(a.payload_json,'$.type') AS product
        FROM of_resource_records t JOIN of_resource_records a
          ON a.connection_id=t.connection_id AND a.resource='accounts' AND a.parent_id='' AND a.external_id=t.parent_id
        LEFT JOIN of_classification_import_order s ON s.run_id=t.first_run_id
        WHERE t.connection_id=? AND t.resource='transactions' AND t.parent_id=? AND t.external_id=? AND t.state='PRESENT'""",
        key).fetchone()


def _movement(record, view, classifier):
    row = {**dict(record),'data':json.loads(record['payload_json'],parse_float=Decimal)}
    category = _category_key(row['data'],view.id)
    facts = Facts.from_row(row,view.institution,row['product'],category,classifier.scope(view.id))
    return facts, classifier.classify(facts,category)


def _catalog_result(db, decision):
    result = result_definition(decision)
    if 'category_id' in result:
        row = db.execute('SELECT name FROM categories WHERE id=?',(result['category_id'],)).fetchone()
        if row is None:
            raise SyncError('RESOURCE_NOT_FOUND',404)
        result['category'] = row['name']
    if 'subcategory_id' in result:
        row = db.execute('SELECT name FROM of_finance_subcategories WHERE category_id=? AND id=?',
                         (result['category_id'],result['subcategory_id'])).fetchone()
        if row is None:
            raise SyncError('RESOURCE_NOT_FOUND',404)
        result['subcategory'] = row['name']
    return result


def _manual_result(db, previous, decision, partial):
    if not isinstance(decision,dict) or decision.keys()-RESULT_INPUT:
        invalid()
    if partial:
        if not decision:
            invalid()
        merged = {key:value for key,value in previous.items() if key in RESULT_INPUT and value is not None}
        merged['category'] = merged.get('category') or 'Sem categoria'
        if 'category_id' in decision or 'category' in decision:
            for key in ('category_id','subcategory_id','subcategory'):
                merged.pop(key,None)
        if 'subcategory' in decision or 'subcategory_id' in decision:
            merged.pop('subcategory_id',None)
            merged.pop('subcategory',None)
        if 'participation' in decision and decision['participation']!='EXCLUDE':
            merged.pop('exclusion_reason',None)
        if 'nature' in decision and decision['nature']!='INVESTMENT_INCOME':
            merged.pop('provent',None)
        if 'nature' in decision and decision['nature']!='REDEMPTION':
            merged.pop('principal_only',None)
        decision = {**merged,**decision}
    if 'category_id' in decision and 'category' not in decision:
        decision = {**decision,'category':'Sem categoria'}
    return {**_catalog_result(db,{**decision,'review':'CONFIRMED'}),'origin':'MANUAL'}


def _impact(rows):
    totals = defaultdict(lambda: [0,0,Decimal(0),Decimal(0),Decimal(0)])
    for facts, before, after, state in rows:
        old, new = (classification_contract(dec,facts) for dec in (before,after))
        key = (facts.key[0],facts.key[1],facts.institution,facts.direction,facts.currency or '')
        total = totals[key]
        total[0] += 1
        total[1] += facts.amount is None
        if facts.amount is not None:
            with localcontext() as context:
                context.prec = 90
                amount = abs(facts.amount)
                total[2] += amount
                if old['included']:
                    total[3] += amount
                if (new if state=='apply' else old)['included']:
                    total[4] += amount
    return {'basis':'DIRECT_CLASSIFICATION', 'groups':[
        {'connection_id':cid,'account_id':account,'institution':label,'direction':direction,'currency':currency or None,
         'count':count,'unavailable_amounts':missing,
         'amount':format(amount,'f') if count>missing else None,
         'included_before':format(before,'f') if count>missing else None,
         'included_after':format(after,'f') if count>missing else None}
        for (cid,account,label,direction,currency),(count,missing,amount,before,after) in sorted(totals.items())]}



def _scope(raw):
    if not isinstance(raw, dict) or set(raw) != {'start','end','currency','history'} or type(raw['history']) is not bool:
        invalid()
    start, end, currency = (string(raw[key], maximum) for key,maximum in (('start',10),('end',10),('currency',3)))
    if len(start)!=10 or len(end)!=10 or not civil(start) or not civil(end) or start>end:
        invalid('INVALID_PERIOD')
    if len(currency)!=3 or not all('A' <= char <= 'Z' for char in currency):
        invalid()
    return raw


def _required(body, fields, optional=()):
    if not set(fields) <= body.keys() or body.keys() - set(fields) - set(optional):
        invalid()


def _identity(raw):
    if not isinstance(raw, dict):
        invalid()
    keys = ('connection_id','account_id','transaction_id')
    _required(raw, keys)
    return tuple(string(raw[key], 200 if key != 'connection_id' else 64) for key in keys)


def _revision(value, *, new=False):
    if type(value) is not int or not (0 if new else 1) <= value < 2**31:
        invalid()
    return value


def _current_rule(db,id):
    row = db.execute("""SELECT v.* FROM of_classification_rules r
        JOIN of_classification_rule_revisions v ON v.rule_id=r.id AND v.revision=r.revision
        WHERE r.id=?""",(id,)).fetchone()
    return ({**json.loads(row['definition_json']),'id':id,'revision':row['revision'],
             'updated_at':row['recorded_at']} if row else None)


def _scope_rule(db,settings,rule,history=False):
    cond = rule['conditions']
    cid = cond['connection_id']
    view = connection_views(db,settings).get(cid)
    if not view or (not history and (view.historical or not view.enabled)):
        raise SyncError('CLASSIFICATION_SCOPE_UNAVAILABLE',409)
    if cond.get('account_id') and not db.execute("""SELECT 1 FROM of_resource_records
        WHERE connection_id=? AND resource='accounts' AND parent_id='' AND external_id=?""",
        (cid,cond['account_id'])).fetchone():
        raise SyncError('RESOURCE_NOT_FOUND',404)
    return view


def _append(db,key,action,stamp,actor,decision,previous,previous_json,*,effective=None,batch=None,reverses=None,manual_batch=None):
    if manual_batch is None:
        return db.execute("""INSERT INTO of_classification_events
            (connection_id,account_id,transaction_id,action,recorded_at,actor,decision_json,previous_event,previous_json,previous_effective_json,batch_id,reverses_event)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (*key,action,stamp,actor,decision,previous,previous_json,effective,batch,reverses)).lastrowid
    return db.execute("""INSERT INTO of_classification_events
        (connection_id,account_id,transaction_id,action,recorded_at,actor,decision_json,previous_event,previous_json,previous_effective_json,batch_id,reverses_event,manual_batch_id)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (*key,action,stamp,actor,decision,previous,previous_json,effective,batch,reverses,manual_batch)).lastrowid


def _last(db,key):
    row = db.execute("""SELECT id,decision_json FROM of_classification_events
        WHERE connection_id=? AND account_id=? AND transaction_id=? ORDER BY id DESC LIMIT 1""",key).fetchone()
    return (row['id'],row['decision_json']) if row else (None,None)


def _category_key(data,cid):
    from .open_finance_analytics import _category
    return _category(data,cid)['key']


class ClassificationAdmin:
    def __init__(self, service):
        self.service = service

    def dispatch(self, action, body, query, actor, *, scoped_replay=False):
        if query and (action not in ('audit',) or set(query) != {'before'}):
            invalid()
        if action.startswith('bulk_'):
            from . import open_finance_bulk as bulk
            from .open_finance_adjusted_sources import PROJECTION_SECONDS
            with closing(self.service._db()) as db:
                if action in ('bulk_apply','bulk_category_apply'):
                    return bulk.apply(self,db,body,actor,category_only=action=='bulk_category_apply')
                with read_view(db,seconds=PROJECTION_SECONDS) as deadline:
                    if action in ('bulk_preview','bulk_category_preview'):
                        return bulk.preview(self,db,body,deadline,category_only=action=='bulk_category_preview')[0]
                    if action=='bulk_purpose_review':
                        return bulk.purpose_review(db,self.service.settings,body)
                    if action=='bulk_result':
                        return bulk.result(db,body)
                    if action in ('bulk_groups','bulk_coverage'):
                        result = bulk.read(db,self.service.settings,action,body)
                        if time.monotonic()>deadline:
                            raise SyncError('QUERY_BUDGET_EXCEEDED',503)
                        return result
            raise SyncError('NOT_FOUND',404)
        if action in ('catalog','audit','preview','batch_preview','financial_preview'):
            from .open_finance_adjusted_sources import PROJECTION_SECONDS
            seconds = PROJECTION_SECONDS if action=='financial_preview' or action=='batch_preview' and 'projection' in body else None
            with closing(self.service._db()) as db, read_view(db,seconds=seconds) as deadline:
                if action=='catalog':
                    _required(body,())
                    return self.catalog(db)
                if action=='audit':
                    _required(body,())
                    raw = query.get('before',['9223372036854775807'])[0]
                    if not raw.isascii() or not raw.isdecimal() or len(raw)>19 or int(raw)>2**63-1:
                        invalid()
                    return self.audit(db,int(raw))
                if action=='financial_preview':
                    _required(body,('id','revision','scope'),('projection',))
                    request = {key:body[key] for key in ('id','revision','scope')}
                    direct,plan = self._plan(db,request)
                    adjusted = self._adjusted(db,request,plan,body.get('projection'),deadline)
                    return {'direct':direct,'adjusted':adjusted,
                            'financial_digest':self._financial_digest(direct['digest'],adjusted)}
                if action=='batch_preview':
                    _required(body,('selection','decision'),('projection','replace'))
                    direct,plan = self.batch_plan(db,{key:body[key] for key in ('selection','decision','replace') if key in body})
                    if 'projection' not in body:
                        return direct
                    adjusted = self._batch_adjusted(db,body['projection'],plan,deadline)
                    return {**direct,'adjusted':adjusted,
                            'financial_digest':self._financial_digest(direct['digest'],adjusted)}
                return self.preview(db,body)
        with closing(self.service._db()) as db, self.service._write(db):
            _, stamp = self.service._time()
            if action=='rule':
                return self.save_rule(db,body,actor,stamp)
            if action=='manual':
                return self.manual(db,body,actor,stamp)
            if action=='apply':
                return self.apply(db,body,actor,stamp,scoped_replay=scoped_replay)
            if action=='undo':
                return self.undo(db,body,actor,stamp)
            if action=='batch_apply':
                return self.batch_apply(db,body,actor,stamp,scoped_replay=scoped_replay)
            if action=='seed':
                return self.seed(db,body,actor,stamp)
            if action=='subcategory':
                return self.subcategory(db,body,actor,'api-classification-subcategory')
        raise SyncError('NOT_FOUND',404)

    def catalog(self,db):
        rules = [_current_rule(db,row['id']) for row in db.execute("SELECT id FROM of_classification_rules ORDER BY id")]
        switches = {rule['native_id']:rule for rule in rules if 'native_id' in rule}
        native = [{**rule,'enabled':switches.get(id,{}).get('enabled',True),
                   'switch_revision':switches.get(id,{}).get('revision',0)} for id,rule in NATIVES.items()]
        return {'natures':NATURES,'provents':PROVENTS,'native':native,
                'rules':[{k:v for k,v in rule.items() if k!='binding'} for rule in rules if 'native_id' not in rule],
                'finance_categories':[row[0] for row in db.execute('SELECT name FROM categories WHERE active=1 ORDER BY name LIMIT 200')],
                **self.contract_catalog(db)}

    def contract_catalog(self,db):
        version = db.execute('PRAGMA user_version').fetchone()[0]
        if version<17:
            return {}
        views = connection_views(db,self.service.settings)
        categories = 'SELECT c.id,c.name,c.active FROM categories c'
        subcategories = 'SELECT c.id,c.category_id,c.name,c.active FROM of_finance_subcategories c'
        if version>=22:
            categories+=' LEFT JOIN finance_taxonomy_order t ON t.category_id=c.id ORDER BY coalesce(t.position,0),c.name'
            subcategories+=' LEFT JOIN finance_taxonomy_order t ON t.subcategory_id=c.id ORDER BY coalesce(t.position,0),c.name'
        else:
            categories+=' ORDER BY c.name'
            subcategories+=' ORDER BY c.name'
        return {'contract_version':2, 'ticker_pattern':TICKER_PATTERN,
                'categories':[dict(row) for row in db.execute(categories)],
                'subcategories':[dict(row) for row in db.execute(subcategories)],
                'itau_connections':[cid for cid,(_,name,_) in connector_evidence(db,views).items()
                                    if views[cid].enabled and bank_name(name)=='Itaú']}

    def subcategory(self,db,body,actor,correlation_id):
        _required(body,('category_id','name'))
        cid = body['category_id']
        label = string(body['name'],80).strip()
        if type(cid) is not int or not db.execute('SELECT 1 FROM categories WHERE id=? AND active=1',(cid,)).fetchone():
            raise SyncError('RESOURCE_NOT_FOUND',404)
        from .domain.catalog import normalize_name
        normalized = normalize_name(label)
        created = db.execute('INSERT INTO of_finance_subcategories(category_id,name,normalized_name) VALUES (?,?,?) '
                             'ON CONFLICT(category_id,normalized_name) DO NOTHING',(cid,label,normalized))
        subcategory = dict(db.execute(
            'SELECT id,category_id,name FROM of_finance_subcategories WHERE category_id=? AND normalized_name=?',
            (cid,normalized)).fetchone())
        if created.rowcount:
            audit_event(db,'SUBCATEGORY',subcategory['id'],'CREATED',actor,correlation_id,self.service.clock,
                        {'category_id':cid,'name':label})
        return subcategory

    def create_subcategory(self, body, actor, correlation_id):
        with closing(self.service._db()) as db, self.service._write(db):
            return self.subcategory(db,body,actor,correlation_id)

    def seed(self,db,body,actor,stamp):
        _required(body,('connection_id',))
        cid = string(body['connection_id'],64)
        view = connection_views(db,self.service.settings).get(cid)
        connector = connector_evidence(db,{cid}).get(cid)
        if not view or not view.enabled or not connector or bank_name(connector[1])!='Itaú':
            raise SyncError('CLASSIFICATION_SCOPE_UNAVAILABLE',409)
        created = []
        for key,description,direction,nature,category,subcategory,prefix in SEEDS:
            identifier = 'seed:'+sha256(encode([cid,connector[2],key]).encode()).hexdigest()
            if _current_rule(db,identifier):
                continue
            result = {'category':category,'nature':nature,'participation':'INCLUDE'}
            if subcategory:
                result['subcategory'] = subcategory
            if nature.startswith('AUTOMATIC_'):
                result.update(participation='EXCLUDE',exclusion_reason='Movimentação automática de saldo')
            if nature=='INVESTMENT_INCOME':
                result.update(provent={'rendimentos':'distribution','dividendos':'dividend','jcp':'interest_equity'}[key],extract_asset=True)
            if key in ('b3','liquidacao'):
                result['review']='SUGGESTED'
            definition = {'name':category + (' / '+subcategory if subcategory else ''),'description':description,
                          'priority':100,'enabled':False,'prospective':False,
                          'conditions':{'connection_id':cid,'connector_id':connector[0],'product':'BANK','currency':'BRL',
                                        'direction':direction,'description':description,'optional_prefix':prefix,
                                        'match':'prefix' if nature=='INVESTMENT_INCOME' else 'exact'},'result':result}
            created.append(self.save_rule(db,{'id':identifier,'revision':0,'rule':definition},actor,stamp,seed=True))
        return {'created':created}

    def save_rule_idempotent(self, body, actor, key, correlation_id):
        identifier = body.get('id') or canonical_payload_hash(['finance-mcp-rule/1', actor, key])[:32]
        revision = body['revision'] + 1
        with closing(self.service._db()) as db, self.service._write(db):
            registry = IdempotencyStore(db)
            fresh = registry.reserve_permanent_operation(
                actor, 'save_classification_rule', key, body, 'CLASSIFICATION_RULE_REVISION',
                revision, correlation_id,
            )
            if fresh:
                _, stamp = self.service._time()
                self.save_rule(db, body, actor, stamp, generated_id=identifier)
        return {'id':identifier,'revision':revision,'replayed':not fresh}

    def validate_rule(self,db,body,*,seed=False,generated_id=None):
        _required(body,('revision','rule'),('id','history','archived'))
        expected = _revision(body['revision'],new=True)
        id = string(body['id'],80) if 'id' in body else (generated_id or uuid4().hex)
        if id.startswith('native:'):
            native_id = id.split(':',1)[1]
            if native_id not in NATIVES or not isinstance(body['rule'],dict) or set(body['rule']) != {'enabled'} or type(body['rule']['enabled']) is not bool:
                invalid()
            definition = {'native_id':native_id,'enabled':body['rule']['enabled']}
        else:
            definition = rule_definition(body['rule'])
            history=body.get('history',False)
            if type(history) is not bool:
                invalid()
            view = _scope_rule(db,self.service.settings,definition,history)
            definition['result'] = _catalog_result(db,definition['result'])
            connector = connector_evidence(db,{view.id}).get(view.id)
            condition = definition['conditions']
            if condition.get('connector_id') and (not connector or connector[0]!=condition['connector_id']):
                raise SyncError('CLASSIFICATION_SCOPE_UNAVAILABLE',409)
            binding = db.execute('SELECT binding_hash FROM of_connections WHERE id=?',(view.id,)).fetchone()
            if binding:
                definition['binding'] = binding[0]
            if 'archived' in body:
                if body['archived'] is not True or definition['enabled']:
                    invalid()
                definition['archived'] = True
        current = _current_rule(db,id)
        actual = current['revision'] if current else 0
        if current and current.get('archived'):
            raise SyncError('CLASSIFICATION_STALE',409)
        if current and current.get('binding') and current['binding']!=definition.get('binding'):
            raise SyncError('CLASSIFICATION_SCOPE_UNAVAILABLE',409)
        if expected!=actual or (not seed and not current and 'id' in body and not id.startswith('native:')):
            raise SyncError('CLASSIFICATION_STALE',409)
        return id,actual,definition,current

    def save_rule(self,db,body,actor,stamp,*,seed=False,generated_id=None):
        id,actual,definition,current = self.validate_rule(db,body,seed=seed,generated_id=generated_id)
        if (not current and db.execute("SELECT count(*) FROM of_classification_rules").fetchone()[0]>=MAX_RULES
            or db.execute("SELECT count(*) FROM of_classification_rule_revisions").fetchone()[0]>=MAX_REVISIONS):
            raise SyncError('CLASSIFICATION_LIMIT',409)
        revision = actual+1
        db.execute("""INSERT INTO of_classification_rules(id,revision) VALUES (?,?)
            ON CONFLICT(id) DO UPDATE SET revision=excluded.revision""",(id,revision))
        cutoff = db.execute("SELECT coalesce(max(sequence),0) FROM of_classification_import_order").fetchone()[0]
        db.execute("""INSERT INTO of_classification_rule_revisions(rule_id,revision,after_run,recorded_at,actor,definition_json)
                       VALUES (?,?,?,?,?,?)""",(id,revision,cutoff,stamp,actor,encode(definition)))
        return {'id':id,'revision':revision}

    def manual(self,db,body,actor,stamp):
        _required(body,('identity','event','decision'),('partial',))
        key = _identity(body['identity'])
        if type(body.get('partial',False)) is not bool:
            invalid()
        if body['event'] is not None and (type(body['event']) is not int or not 0<body['event']<2**63):
            invalid()
        view = connection_views(db,self.service.settings).get(key[0])
        record = _present_movement(db,key)
        if view is None or record is None:
            raise SyncError('RESOURCE_NOT_FOUND',404)
        previous, raw = _last(db,key)
        if previous!=body['event']:
            raise SyncError('CLASSIFICATION_STALE',409)
        _, estimate = _movement(record,view,Classifier(db,{view.id}))
        decision = encode(_manual_result(db,estimate,body['decision'],body.get('partial',False)))
        if decision==raw:
            return {'event':previous}
        return {'event':_append(db,key,'MANUAL',stamp,actor,decision,previous,raw,effective=encode(estimate))}

    def batch_plan(self,db,body):
        _required(body,('selection','decision'),('replace',))
        if type(body.get('replace',False)) is not bool:
            invalid()
        selection = body['selection']
        if not isinstance(selection,list) or not 1<=len(selection)<=100:
            invalid()
        selected = {}
        for item in selection:
            if not isinstance(item,dict):
                invalid()
            _required(item,('identity','event'))
            key = _identity(item['identity'])
            if key in selected or item['event'] is not None and (type(item['event']) is not int or not 0<item['event']<2**63):
                invalid()
            selected[key] = item['event']
        classifier = Classifier(db,{key[0] for key in selected})
        views = connection_views(db,self.service.settings)
        signature = sha256(encode(body).encode())
        plan, impact, items = [], [], []
        for key,event in sorted(selected.items()):
            record, view = _present_movement(db,key), views.get(key[0])
            if record is None or view is None:
                raise SyncError('RESOURCE_NOT_FOUND',404)
            previous, raw = _last(db,key)
            if event!=previous:
                raise SyncError('CLASSIFICATION_STALE',409)
            facts, before = _movement(record,view,classifier)
            after = _manual_result(db,before,body['decision'],not body.get('replace',False))
            signature.update(encode([key,record['payload_hash'],previous,before,after]).encode())
            state = 'unchanged' if raw==encode(after) else 'apply'
            if state=='apply':
                plan.append((key,previous,raw,encode(before),encode(after)))
            impact.append((facts,before,after,state))
            items.append({'identity':dict(zip(('connection_id','account_id','transaction_id'),key)),
                          'date':facts.date,'previous':classification_contract(before,facts),
                          'proposed':classification_contract(after,facts),'state':state})
        dates = [item['date'] for item in items if item['date']]
        return {'digest':signature.hexdigest(),'count':len(items),'applicable':len(plan),
                'start':min(dates,default=None),'end':max(dates,default=None),
                'items':items,'impact':_impact(impact)},plan

    def _batch_adjusted(self,db,projection,plan,deadline=None,*,token_only=False):
        from .open_finance_adjusted import Filters
        if not isinstance(projection,dict) or projection.keys() & {'view','snapshot','diagnostics','page','page_size','disposition'}:
            invalid()
        filters = Filters.from_query({key:[value] for key,value in projection.items()})
        scope = {'start':filters.start,'end':filters.end,'history':filters.history,
                 'currency':filters.conditions['currency']}
        return self._adjusted(db,{'scope':scope},plan,projection,deadline,token_only=token_only)

    def batch_apply(self,db,body,actor,stamp,*,scoped_replay=False):
        _required(body,('selection','decision','confirmed','digest'),('projection','financial_digest','replace'))
        if ('projection' in body)!=('financial_digest' in body):
            invalid()
        if 'financial_digest' in body:
            string(body['financial_digest'],64)
        if body['confirmed'] is not True:
            invalid('CLASSIFICATION_CONFIRMATION_REQUIRED')
        digest = string(body['digest'],64)
        request = {key:body[key] for key in ('selection','decision','replace') if key in body}
        stored = {**request,**{key:body[key] for key in ('projection','financial_digest') if key in body}}
        encoded = encode(stored)
        existing = db.execute('SELECT * FROM of_classification_manual_batches WHERE preview_digest=?',(digest,)).fetchone()
        if existing:
            if existing['request_json']!=encoded or scoped_replay and existing['actor']!=actor:
                raise SyncError('CLASSIFICATION_STALE',409)
            return {'id':existing['id'],'applied':existing['applied_count'],'replayed':True}
        preview, plan = self.batch_plan(db,request)
        if preview['digest']!=digest:
            raise SyncError('CLASSIFICATION_STALE',409)
        if 'financial_digest' in body:
            adjusted = self._batch_adjusted(db,body['projection'],plan,token_only=True)
            if body['financial_digest']!=self._financial_digest(digest,adjusted):
                raise SyncError('CLASSIFICATION_STALE',409)
        batch = uuid4().hex
        db.execute('INSERT INTO of_classification_manual_batches VALUES (?,?,?,?,?,?)',
                   (batch,digest,encoded,len(plan),stamp,actor))
        for key,previous,raw,before,after in plan:
            _append(db,key,'MANUAL',stamp,actor,after,previous,raw,effective=before,manual_batch=batch)
        return {'id':batch,'applied':len(plan),'replayed':False}

    def _plan(self,db,body):
        _required(body,('id','revision','scope'))
        id = string(body['id'],80)
        revision = _revision(body['revision'])
        scope = _scope(body['scope'])
        rule = _current_rule(db,id)
        if not rule or 'native_id' in rule or rule.get('archived') or revision!=rule['revision']:
            raise SyncError('CLASSIFICATION_STALE',409)
        view = _scope_rule(db,self.service.settings,rule,scope['history'])
        cid = view.id
        condition = rule['conditions']
        if condition.get('currency') and scope['currency'] not in ('ALL',condition['currency']):
            invalid()
        classifier = Classifier(db,{cid})
        latest = [_current_rule(db,row['id']) for row in db.execute(
            "SELECT id FROM of_classification_rules WHERE id<>? AND id NOT LIKE 'native:%' ORDER BY id",(id,))]
        competitors = [(r,normalize(r['conditions']['description'])) for r in latest if r['enabled'] and
                       r['conditions']['connection_id']==cid and r['priority']>=rule['priority']]
        query = """SELECT t.connection_id,t.parent_id,t.external_id,t.payload_json,t.payload_hash,t.last_run_id,
                    coalesce(s.sequence,0) AS first_sequence,json_extract(a.payload_json,'$.type') AS product
            FROM of_resource_records t JOIN of_resource_records a
                ON a.connection_id=t.connection_id AND a.resource='accounts' AND a.parent_id='' AND a.external_id=t.parent_id
            LEFT JOIN of_classification_import_order s ON s.run_id=t.first_run_id
            WHERE t.connection_id=? AND t.resource='transactions' AND t.state='PRESENT'
              AND (?='ALL' OR json_extract(t.payload_json,'$.currencyCode')=?)
              AND substr(json_extract(t.payload_json,'$.date'),1,10) BETWEEN ? AND ?
              AND (? IS NULL OR t.parent_id=?)
              AND (? IS NULL OR json_extract(a.payload_json,'$.type')=?)
              AND (? IS NULL OR json_extract(t.payload_json,'$.type')=?)
            ORDER BY t.parent_id,t.external_id LIMIT ?"""
        # Narrow the candidate scan only by conditions equivalent to the Facts matcher.
        # Direction "unknown" still goes through the Python matcher.
        currency = condition.get('currency',scope['currency'])
        account,product = condition.get('account_id'),condition.get('product')
        direction = {'incoming':'CREDIT','outgoing':'DEBIT'}.get(condition.get('direction'))
        snapshots = db.execute(query,(cid,currency,currency,scope['start'],scope['end'],
                                     account,account,product,product,direction,direction,MAX_MATCHES+1)).fetchall()
        if len(snapshots)>MAX_MATCHES:
            raise SyncError('CLASSIFICATION_LIMIT',409)
        signature = sha256(encode([id,revision,scope,latest]).encode())
        plan = []
        counts = Counter()
        categories = Counter()
        natures = Counter()
        samples = {state:[] for state in ('apply','manual','conflict','unchanged','ineligible')}
        target = custom_decision(id,revision,rule)
        impact = []
        connector = classifier.scope(cid)
        if rule.get('binding') and connector[2]!=rule['binding']:
            raise SyncError('CLASSIFICATION_SCOPE_UNAVAILABLE',409)
        normalized = normalize(condition['description'])
        for snapshot in snapshots:
            row = {**dict(snapshot),'data':json.loads(snapshot['payload_json'],parse_float=Decimal)}
            data = row['data']
            day = civil(data.get('date'))
            if day is None:
                continue
            category = _category_key(data,cid)
            facts = Facts.from_row(row,view.institution,row['product'],category,connector)
            if not matches(condition,facts,normalized):
                continue
            proposal = custom_decision(id,revision,rule,facts)
            encoded_target = encode(proposal)
            classification = classifier.classify(facts,category)
            previous, stored = classifier.overrides.get(facts.key,(None,None))
            raw = _last(db,facts.key)[1] if stored is not None and classification['origin']!='MANUAL' else None
            counts['matched']+=1
            categories[classification['category'] or data.get('category') or 'Sem categoria']+=1
            natures[classification['nature']]+=1
            proposed = [r for r,term in competitors if (not r.get('binding') or r['binding']==facts.binding) and matches(r['conditions'],facts,term)
                        and (r['priority']>rule['priority'] or r['result']!=rule['result'])]
            if classification['origin']=='MANUAL':
                state = 'manual'
            elif proposal.get('asset_review') or preserves_fixed_income(rule,classification):
                state = 'ineligible'
            elif proposed or (classification['origin']=='CUSTOM' and classification.get('priority',-1)>rule['priority']):
                state = 'conflict'
            elif raw==encoded_target:
                state = 'unchanged'
            else:
                state = 'apply'
                plan.append((facts.key,previous,raw,encode(classification),encoded_target))
            counts[state]+=1
            impact.append((facts,classification,proposal,state))
            signature.update(encode([facts.key,snapshot['payload_hash'],previous,state,classification,proposal,connector]).encode())
            if len(samples[state])<4:
                samples[state].append({'description':facts.description,'date':day,'category':classification['category'] or data.get('category'),
                               'nature':classification['nature'],'state':state, 'previous':classification_contract(classification,facts),
                                'proposed':classification_contract(proposal,facts)})
        preview = {'digest':signature.hexdigest(),'counts':dict(counts),'categories':dict(categories),
                   'natures':dict(natures),'sample':[row for rows in samples.values() for row in rows],'target':target,'institution':view.institution,'scope':scope,'can_apply':rule['enabled'],
                   'impact':_impact(impact)}
        return preview,plan

    def preview(self,db,body):
        preview,_ = self._plan(db,body)
        return preview

    def _adjusted(self,db,request,plan,projection,deadline=None,*,token_only=False):
        from .open_finance_adjusted import financial_preview
        if deadline is None:
            from .open_finance_adjusted_sources import PROJECTION_SECONDS
            deadline = time.monotonic()+PROJECTION_SECONDS
        return financial_preview(db,self.service.settings,self.service.clock.today(),request['scope'],
                                 plan,projection,deadline,token_only=token_only)

    @staticmethod
    def _financial_digest(digest,adjusted):
        return sha256(encode([digest,adjusted['snapshot'],adjusted['filters']]).encode()).hexdigest()

    def apply(self,db,body,actor,stamp,*,scoped_replay=False):
        _required(body,('id','revision','scope','digest','confirmed'),('financial_digest','projection'))
        if 'projection' in body and 'financial_digest' not in body:
            invalid()
        stored_scope = body['scope']
        if 'financial_digest' in body:
            string(body['financial_digest'],64)
            stored_scope = {**_scope(stored_scope),'financial_digest':body['financial_digest'],
                            'projection':body.get('projection')}
        digest = string(body['digest'],64)
        if body['confirmed'] is not True:
            invalid('CLASSIFICATION_CONFIRMATION_REQUIRED')
        request = {key:body[key] for key in ('id','revision','scope')}
        already = db.execute("SELECT * FROM of_classification_batches WHERE preview_digest=?",(digest,)).fetchone()
        if already:
            if scoped_replay and already['actor']!=actor:
                raise SyncError('CLASSIFICATION_STALE',409)
            if (already['rule_id'],already['rule_revision'],already['scope_json']) != (
                request['id'],request['revision'],encode(stored_scope)
            ):
                raise SyncError('CLASSIFICATION_STALE',409)
            return {'id':already['id'],'replayed':True}
        rule = _current_rule(db,string(request['id'],80))
        if not rule or not rule['enabled']:
            raise SyncError('CLASSIFICATION_STALE',409)
        preview,plan = self._plan(db,request)
        if preview['digest']!=digest:
            raise SyncError('CLASSIFICATION_STALE',409)
        if 'financial_digest' in body:
            adjusted = self._adjusted(db,request,plan,body.get('projection'),token_only=True)
            if body['financial_digest']!=self._financial_digest(digest,adjusted):
                raise SyncError('CLASSIFICATION_STALE',409)
        batch = uuid4().hex
        db.execute("""INSERT INTO of_classification_batches(id,preview_digest,rule_id,rule_revision,created_at,actor,scope_json)
            VALUES (?,?,?,?,?,?,?)""",(batch,digest,request['id'],request['revision'],stamp,actor,encode(stored_scope)))
        for key,previous,previous_json,effective,decision in plan:
            _append(db,key,'BATCH',stamp,actor,decision,previous,previous_json,effective=effective,batch=batch)
        return {'id':batch,'applied':len(plan),'replayed':False}

    def _undo_events(self, db, id):
        manual = db.execute('PRAGMA user_version').fetchone()[0]>=17 and db.execute(
            'SELECT 1 FROM of_classification_manual_batches WHERE id=?',(id,)).fetchone()
        if not manual and not db.execute("SELECT 1 FROM of_classification_batches WHERE id=?",(id,)).fetchone():
            raise SyncError('RESOURCE_NOT_FOUND',404)
        column,action = ('manual_batch_id','MANUAL') if manual else ('batch_id','BATCH')
        query = f"""SELECT e.*,c.id AS current_event,c.decision_json AS current_json,
                    EXISTS(SELECT 1 FROM of_classification_events u WHERE u.reverses_event=e.id) AS restored
            FROM of_classification_events e
            LEFT JOIN of_classification_events c ON c.id=(SELECT max(r.id) FROM of_classification_events r
                WHERE r.connection_id=e.connection_id AND r.account_id=e.account_id AND r.transaction_id=e.transaction_id)
            WHERE e.{column}=? AND e.action=? ORDER BY e.id"""
        return bool(manual), db.execute(query,(id,action)).fetchall()

    def _undo_preview(self, db, id):
        _, events = self._undo_events(db, id)
        revisions, sample = [], []
        for event in events:
            key = tuple(event[field] for field in ('connection_id','account_id','transaction_id'))
            current = event['current_event']
            revisions.append([event['id'],current])
            if len(sample) < 50:
                sample.append({'identity':dict(zip(('connection_id','account_id','transaction_id'),key)),
                               'current_event':current,'batch_event':event['id'],
                               'eligible':current==event['id']})
        eligible = sum(previous==current for previous,current in revisions)
        return {'id':id,'digest':canonical_payload_hash([id,revisions]),'affected':len(revisions),
                'eligible':eligible,'protected_or_changed':len(revisions)-eligible,'sample':sample}

    def preview_undo(self, id):
        with closing(self.service._db()) as db, read_view(db):
            return self._undo_preview(db, id)

    def undo_confirmed(self, id, digest, actor, key, correlation_id):
        with closing(self.service._db()) as db, self.service._write(db):
            registry = IdempotencyStore(db)
            fresh = registry.reserve_permanent_operation(
                actor, 'undo_classification_batch', key, {'id':id,'digest':digest},
                'CLASSIFICATION_BATCH', 0, correlation_id)
            if not fresh:
                return {'id':id,'replayed':True}
            if self._undo_preview(db,id)['digest']!=digest:
                raise SyncError('CLASSIFICATION_STALE',409)
            _, stamp = self.service._time()
            return {'id':id,'replayed':False,**self.undo(db,{'id':id,'confirmed':True},actor,stamp,preview_bound=True)}

    def undo(self,db,body,actor,stamp,*,preview_bound=False):
        _required(body,('id','confirmed'))
        id = string(body['id'],40)
        if body['confirmed'] is not True:
            invalid('CLASSIFICATION_CONFIRMATION_REQUIRED')
        manual, events = self._undo_events(db,id)
        if manual and not preview_bound and db.execute("""SELECT 1 FROM of_classification_manual_batches
                WHERE id=? AND json_type(request_json,'$.bulk')='object'""",(id,)).fetchone():
            invalid('CLASSIFICATION_CONFIRMATION_REQUIRED')
        counts = Counter()
        for event in events:
            key = tuple(event[field] for field in ('connection_id','account_id','transaction_id'))
            current, raw = event['current_event'],event['current_json']
            if current==event['id']:
                _append(db,key,'UNDO',stamp,actor,event['previous_json'],current,raw,batch=None if manual else id,reverses=current,manual_batch=id if manual else None)
                counts['restored']+=1
            elif event['restored']:
                counts['already_restored']+=1
            else:
                counts['conflicts']+=1
        return dict(counts)

    def audit(self,db,before):
        events = []
        for row in db.execute("""SELECT id,action,connection_id,batch_id,previous_event,reverses_event,coalesce(previous_effective_json,previous_json) AS previous_json,decision_json,recorded_at,actor
                                  FROM of_classification_events WHERE id<? ORDER BY id DESC LIMIT 50""",(before,)):
            event = dict(row)
            for key in ('decision','previous'):
                value = event.pop(key+'_json')
                event[key] = json.loads(value) if value else None
            events.append(event)
        batches = [{**dict(row),'scope':json.loads(row['scope_json'])} for row in db.execute(
            "SELECT id,rule_id,rule_revision,created_at,actor,scope_json FROM of_classification_batches ORDER BY rowid DESC LIMIT 50")]
        rules = [{**dict(row),'definition':json.loads(row['definition_json'])} for row in db.execute(
            "SELECT rule_id,revision,recorded_at,actor,definition_json FROM of_classification_rule_revisions ORDER BY rowid DESC LIMIT 50")]
        for row in batches+rules:
            row.pop('scope_json',None)
            row.pop('definition_json',None)
            if 'definition' in row:
                row['definition'].pop('binding',None)
        if db.execute('PRAGMA user_version').fetchone()[0]>=17:
            batches.extend({**dict(row),'manual':True,'scope':{}}
                           for row in db.execute("""SELECT id,recorded_at AS created_at,actor,applied_count,
                               coalesce(json_type(request_json,'$.bulk')='object',0) AS bulk
                               FROM of_classification_manual_batches ORDER BY rowid DESC LIMIT 50"""))
        prospective = []
        if policy_cutoff(db) is not None:
            rows = db.execute('SELECT id,connection_id,account_id,transaction_id,run_id,recorded_at,decision_json '
                              'FROM of_classification_prospective_events ORDER BY id DESC LIMIT 50')
            for row in rows:
                item = dict(row)
                item['decision'] = json.loads(item.pop('decision_json'))
                prospective.append(item)
        return {'events':events,'batches':batches,'rules':rules,'prospective_events':prospective,
                'before':events[-1]['id'] if len(events)==50 else None}


def dispatch(app,operation,identity,body,query):
    action = operation.removeprefix('classification_')
    if identity.role!='UI' or identity.client_id!='UI:local' or not identity.csrf:
        raise SyncError('FORBIDDEN',403)
    try:
        admin = ClassificationAdmin(OpenFinanceService(app.settings,app.clock))
        if action=='bulk_undo_preview':
            _required(body,('id',))
            return admin.preview_undo(string(body['id'],40)),200
        if action=='bulk_undo_confirm':
            _required(body,('id','digest','confirmed','idempotency_key'))
            if body['confirmed'] is not True:
                invalid('CLASSIFICATION_CONFIRMATION_REQUIRED')
            return admin.undo_confirmed(string(body['id'],40),string(body['digest'],64),identity.client_id,
                                        string(body['idempotency_key'],128),'web-classification-undo'),200
        return admin.dispatch(action,body,query,identity.client_id),200
    except sqlite3.Error:
        raise SyncError('CLASSIFICATION_STORAGE_UNAVAILABLE',503) from None
