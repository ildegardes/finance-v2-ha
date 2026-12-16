"""Shared review of historical classification and atomic grouped decisions."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, localcontext
from functools import lru_cache
from hashlib import sha256
import json
import re
from uuid import uuid4

from .open_finance import SyncError
from .open_finance_adjusted_sources import PROJECTION_SECONDS
from .open_finance_classification import (
    COMMERCIAL_CONDITIONS, Classifier, Facts, NATURES, bank_name, classification_contract, custom_decision,
    encode, invalid, money, native, normalize, rule_precedence, string,
)
from .open_finance_classification_admin import (
    MAX_MATCHES, RESULT_INPUT, _append, _category_key, _identity, _impact, _manual_result, _required,
)
from .open_finance_query import civil, read_view
from .open_finance_registry import connection_views

DEFAULT_LIMIT = 1500
MAX_LIMIT = 2000
PAGE_LIMIT = 50
IDENTITY = ('connection_id','account_id','transaction_id')
SCOPE = (*IDENTITY[:2], 'start', 'end', 'product', 'direction', 'currency', 'status')
CONFIDENCE = ('HIGH','MEDIUM','LOW')
GEOGRAPHY = re.compile(r'(?: *niter(?:oi|o|i) *bra| *rio *de *janeiro? *bra)$')
INSTALLMENT = re.compile(r' (?:parcela|parc) [0-9]{1,2} [0-9]{1,2}$')
CARD_INSTALLMENT = re.compile(r'\s+(?:parc(?:ela)?\s*)?(\d{1,2})\s*/\s*(\d{1,2})\s*$',re.I)
GENERIC = re.compile(r'^(?:pix|pagamento|transferencia|mercado pago|paypal|picpay|pagseguro|mercado livre|amazon|shopee|zigpay|paygo)(?: |$)')


@dataclass
class Movement:
    facts: Facts
    decision: dict
    state: str
    fingerprint: tuple
    previous_json: str | None
    protected: bool
    provider_merchant: str | None = None
    mcc: str | None = None

    @property
    def merchant(self):
        original = self.facts.description
        installment = CARD_INSTALLMENT.search(original) if self.facts.product=='CREDIT' else None
        text = (normalize(original[:installment.start()]) if installment and
                0<int(installment[1])<=int(installment[2])<=48 else self.facts.normalized)
        value = INSTALLMENT.sub('', GEOGRAPHY.sub('', text))
        value = GEOGRAPHY.sub('',value)
        if re.fullmatch(r'raia(?:[0-9]+| drogasil(?: sa)?)',value):
            value = 'raia drogasil'
        return value or self.facts.normalized

    @property
    def context(self):
        facts = self.facts
        return (*facts.key[:2], facts.product, facts.direction, facts.currency, self.merchant)


def _scope(raw):
    _required(raw,(),SCOPE)
    for key,value in raw.items():
        string(value,200)
        if key in ('start','end') and (len(value)!=10 or civil(value)!=value):
            invalid('INVALID_PERIOD')
    if raw.get('start','')>raw.get('end','9999-12-31'):
        invalid('INVALID_PERIOD')
    for key,values in (('product',('BANK','CREDIT')),('status',('POSTED','PENDING')),
                       ('direction',('incoming','outgoing','unknown'))):
        if key in raw and raw[key] not in values:
            invalid()
    if 'currency' in raw and not re.fullmatch('[A-Z]{3}',raw['currency']):
        invalid()
    return raw


def _movements(db, settings, scope, *, identities=None):
    views = connection_views(db,settings)
    ids = sorted(cid for cid,view in views.items() if view.enabled and not view.historical
                 and cid==scope.get('connection_id',cid))
    norm = lru_cache(maxsize=4096)(normalize)
    classifier = Classifier(db,ids,normalize_text=norm)
    evidence = {cid:classifier.scope(cid) for cid in ids}
    selected = ("""AND (t.connection_id,t.parent_id,t.external_id) IN
          (SELECT json_extract(value,'$[0]'),json_extract(value,'$[1]'),json_extract(value,'$[2]') FROM json_each(?))"""
                if identities is not None else '')
    rows = db.execute(f"""SELECT t.connection_id,t.parent_id,t.external_id,t.payload_json,t.payload_hash,t.last_run_id,
            coalesce(o.sequence,0) AS first_sequence,json_extract(a.payload_json,'$.type') AS product,
            a.payload_hash AS account_hash,e.decision_json AS previous_json
        FROM of_resource_records t JOIN of_resource_records a
          ON a.connection_id=t.connection_id AND a.resource='accounts' AND a.parent_id='' AND a.external_id=t.parent_id
          AND a.state='PRESENT'
        LEFT JOIN of_classification_import_order o ON o.run_id=t.first_run_id
        LEFT JOIN of_classification_events e ON e.id=(
            SELECT max(c.id) FROM of_classification_events c
            WHERE c.connection_id=t.connection_id AND c.account_id=t.parent_id AND c.transaction_id=t.external_id)
        WHERE t.resource='transactions' AND t.state='PRESENT'
          AND t.connection_id IN (SELECT value FROM json_each(?))
          AND (? IS NULL OR t.parent_id=?)
          AND (? IS NULL OR json_extract(a.payload_json,'$.type')=?)
          AND (? IS NULL OR json_extract(t.payload_json,'$.currencyCode')=?)
          AND (? IS NULL OR substr(json_extract(t.payload_json,'$.date'),1,10)>=?)
          AND (? IS NULL OR substr(json_extract(t.payload_json,'$.date'),1,10)<=?)
          {selected}
        ORDER BY t.connection_id,t.parent_id,t.external_id LIMIT ?""",
        (encode(ids),*(scope.get(k) for k in ('account_id','account_id','product','product','currency','currency',
                                             'start','start','end','end')),
         *((encode(list(identities)),) if identities is not None else ()),MAX_MATCHES+1)).fetchall()
    if len(rows)>MAX_MATCHES:
        raise SyncError('CLASSIFICATION_LIMIT',409)
    decode = json.JSONDecoder(parse_float=Decimal).decode
    movements = []
    for row in rows:
        cid = row['connection_id']
        data = decode(row['payload_json'])
        key = (cid,row['parent_id'],row['external_id'])
        category = _category_key(data,cid)
        facts = Facts.from_observation(key,data,views[cid].institution,row['product'],category,
                                       evidence[cid],row['first_sequence'],row['last_run_id'],normalize_text=norm)
        decision = classifier.classify(facts,category)
        state = classification_contract(decision,facts)['state']
        protected = state=='CLASSIFIED' or decision['origin']=='MANUAL' or row['previous_json'] is not None
        fingerprint = (row['payload_hash'],row['account_hash'],facts.binding,facts.connector_id,facts.observation)
        merchant = data.get('merchant')
        merchant = merchant if isinstance(merchant,dict) else {}
        label = merchant.get('name')
        card = data.get('creditCardMetadata')
        card_mcc = card.get('payeeMCC') if isinstance(card,dict) else None
        mcc = str(card_mcc or merchant.get('mcc') or data.get('mcc',''))
        movements.append(Movement(facts,decision,state,fingerprint,row['previous_json'],protected,
                                  norm(label) if isinstance(label,str) and label.strip() else None,
                                  mcc if re.fullmatch(r'[0-9]{4}',mcc) else None))
    return classifier,movements


def _in_scope(movement, scope):
    facts = movement.facts
    return ((not scope.get('start') or facts.date and facts.date>=scope['start'])
            and (not scope.get('end') or facts.date and facts.date<=scope['end'])
            and facts.direction==scope.get('direction',facts.direction)
            and facts.status==scope.get('status',facts.status))


def _differentiated_merchants(movements):
    groups = defaultdict(lambda:defaultdict(set))
    for movement in movements:
        signals = movement.facts.commercial
        for name in COMMERCIAL_CONDITIONS:
            if signals.get(name) is not None:
                groups[movement.context][name].add(signals[name])
    return {context for context,fields in groups.items() if any(len(values)>1 for values in fields.values())}


def commercial_audit(db, settings, query):
    _required(query,('start','end'),(*SCOPE,'search','provider_category_id','homonyms_only','snapshot','page','page_size'))
    scope = _scope({key:query[key] for key in SCOPE if key in query})
    search = normalize(string(query['search'],160)) if 'search' in query else ''
    category = query.get('provider_category_id')
    expected = query.get('snapshot')
    homonyms_only = query.get('homonyms_only','0')
    if ((category is not None and not re.fullmatch(COMMERCIAL_CONDITIONS['provider_category_id'],category))
        or (expected is not None and not re.fullmatch('[a-f0-9]{64}',expected))
        or homonyms_only not in ('0','1') or not re.fullmatch(r'[1-9][0-9]{0,7}',query.get('page','1'))
        or query.get('page_size','50') not in ('25','50','100')):
        invalid()
    page, size = int(query.get('page','1')), int(query.get('page_size','50'))
    with read_view(db,seconds=PROJECTION_SECONDS):
        _, movements = _movements(db,settings,scope)
    movements = [movement for movement in movements if _in_scope(movement,scope)]
    homonyms = _differentiated_merchants(movements)
    counts = Counter()
    snapshot = sha256(encode(['FINANCE-COMMERCIAL-AUDIT/1',scope,search,category,homonyms_only]).encode())
    items = []
    for movement in movements:
        facts, decision = movement.facts, movement.decision
        signals = facts.commercial
        snapshot.update(encode([facts.key,movement.fingerprint,decision]).encode())
        differentiated = movement.context in homonyms
        if ((category and signals['provider_category_id']!=category)
            or (search and search not in facts.normalized and search not in normalize(signals['merchant_label'] or ''))
            or (homonyms_only=='1' and not differentiated)):
            continue
        counts['homonym_observations']+=differentiated
        counts[signals['state']]+=1
        counts['rule_conflicts']+=decision['review']=='CONFLICT'
        counts['needs_commercial_review']+=bool(decision.get('commercial_review'))
        items.append(movement)
    revision = snapshot.hexdigest()
    if expected is not None and expected!=revision:
        raise SyncError('PROJECTION_STALE',409)
    rows = []
    for movement in items[(page-1)*size:page*size]:
        facts = movement.facts
        rows.append({'classification':classification_contract(movement.decision,facts),
                     'description':facts.description,'commercial_evidence':facts.commercial,
                     'differentiated_homonym':movement.context in homonyms,'content_is_untrusted':True})
    return {'contract':'FINANCE-COMMERCIAL-AUDIT/1','snapshot':revision,'page':page,'page_size':size,
            'total':len(items),'has_more':page*size<len(items),'counts':dict(counts),'items':rows}


def _suggest(classifier, movement, history, candidates):
    facts = movement.facts
    if movement.decision['review']=='CONFLICT':
        return 'LOW','PROSPECTIVE_RULE_CONFLICT',None
    if candidates:
        priority, rule_id, revision, rule = candidates[0]
        top = [entry[3]['result'] for entry in candidates if rule_precedence(entry[3])==rule_precedence(rule)]
        if len({encode(result) for result in top})!=1:
            return 'LOW','HISTORICAL_RULE_CONFLICT',None
        proposed = custom_decision(rule_id,revision,rule,facts)
        if proposed['nature']=='UNKNOWN' or proposed.get('asset_review'):
            return 'LOW',proposed.get('asset_review','RULE_REQUIRES_REVIEW'),None
        return ('HIGH' if proposed.get('review')=='CONFIRMED' else 'MEDIUM'),'HISTORICAL_RULE',proposed
    proposed = native(facts,classifier.normalize_text,operational=True)
    if (proposed and proposed['rule_id'] not in classifier.disabled_natives and facts.connector_id
        and bank_name(facts.connector_name)):
        return ('HIGH' if proposed['review']=='CONFIRMED' else 'MEDIUM'),'NATIVE_PATTERN',proposed
    if GENERIC.match(movement.merchant):
        return 'LOW','GENERIC_DESCRIPTION',None
    if len(history)>1:
        return 'LOW','HISTORY_CONFLICT',None
    if history:
        encoded,count = next(iter(history.items()))
        return ('HIGH' if count>=3 else 'MEDIUM'),'CONFIRMED_HISTORY',json.loads(encoded)
    return 'LOW','NO_EVIDENCE',None


def _decision_fields(decision):
    return {key:value for key,value in decision.items() if key in RESULT_INPUT and value is not None}


def _provider_context(movement):
    facts = movement.facts
    merchant = movement.provider_merchant
    if merchant and not GENERIC.match(merchant) and facts.amount and facts.status=='POSTED':
        return (*facts.key[:2],facts.product,facts.direction,facts.currency,merchant)


def _provider_history(movement, candidates):
    facts = movement.facts
    similar = [item for item in candidates
               if abs(abs(item.facts.amount)-abs(facts.amount))*5<=abs(facts.amount)
               and (movement.mcc is not None and movement.mcc==item.mcc
                    or facts.category not in ('missing','uncategorized') and facts.category==item.facts.category)]
    classifications = {encode(_decision_fields(item.decision)) for item in similar}
    if len(classifications)>1:
        return 'LOW','PROVIDER_HISTORY_CONFLICT',None,len(similar)
    if classifications and len({item.facts.date for item in similar})>=2:
        return 'MEDIUM','PROVIDER_MERCHANT_HISTORY',json.loads(next(iter(classifications))),len(similar)
    return 'LOW','NO_EVIDENCE',None,len(similar)


def _scan(db,settings,scope):
    classifier,movements = _movements(db,settings,scope)
    homonyms = _differentiated_merchants(movements)
    histories = defaultdict(Counter)
    provider_histories = defaultdict(list)
    for movement in movements:
        if movement.state=='CLASSIFIED' and movement.decision['origin'] in ('MANUAL','CUSTOM'):
            histories[movement.context][encode(_decision_fields(movement.decision))]+=1
            provider_key = _provider_context(movement)
            if provider_key:
                provider_histories[provider_key].append(movement)
    rules = {rule_id:{'id':rule_id,'revision':revision,'priority':rule['priority'],
                     'name':rule['name'],'prospective':rule.get('prospective',True),'count':0,
                     'prospective_count':0,'overlap_count':0,'conflict_count':0,
                     'statuses':Counter(),'amounts':defaultdict(Decimal)}
             for by_connection in classifier.rules.values() for rule_id,versions in by_connection.items()
             for _,revision,rule,_ in versions[:1] if rule['enabled'] and not rule.get('archived')}
    groups,counts = {},Counter()
    for movement in movements:
        if not _in_scope(movement,scope):
            continue
        facts = movement.facts
        counts['analyzed']+=1
        if movement.protected:
            decision = movement.decision
            if decision['origin']=='CUSTOM' and decision.get('event') is None and decision.get('rule_id') in rules:
                rules[decision['rule_id']]['prospective_count']+=1
            counts['protected']+=1
            continue
        if movement.state=='QUALITY' or facts.product not in ('BANK','CREDIT'):
            counts['quality']+=1
            continue
        counts[facts.status]+=1
        candidates = classifier.history_candidates(facts)
        history = histories.get(movement.context,{})
        needs_discriminator = (movement.context in homonyms or
                               facts.commercial['state']=='CONFLICTING_MCC_OBSERVATIONS')
        if needs_discriminator:
            candidates = [entry for entry in candidates if rule_precedence(entry[3])[0]]
        similar = sum(history.values())
        if needs_discriminator and not candidates and movement.decision['review']!='CONFLICT':
            confidence,reason,decision = 'LOW','COMMERCIAL_DISCRIMINATOR_REQUIRED',None
        else:
            confidence,reason,decision = _suggest(classifier,movement,history,candidates)
            provider_key = _provider_context(movement)
            if reason in ('NO_EVIDENCE','GENERIC_DESCRIPTION') and provider_key in provider_histories:
                observed = _provider_history(movement,provider_histories[provider_key])
                if observed[1]!='NO_EVIDENCE':
                    confidence,reason,decision,similar = observed
        counts['covered']+=bool(candidates)
        for _,rule_id,_,_ in candidates:
            rule = rules[rule_id]
            rule['count']+=1
            rule['overlap_count']+=len(candidates)>1
            rule['conflict_count']+=reason in ('PROSPECTIVE_RULE_CONFLICT','HISTORICAL_RULE_CONFLICT')
            rule['statuses'][facts.status]+=1
            rule['amounts'][facts.currency]+=abs(facts.amount)
        counts[confidence]+=1
        counts['suggested']+=decision is not None
        decision = _decision_fields(decision) if decision else None
        related = [rule_id for _,rule_id,_,_ in candidates]
        if not related and reason=='PROSPECTIVE_RULE_CONFLICT':
            related = movement.decision.get('conflicts',[])
        id = sha256(encode([movement.context,confidence,reason,decision,related]).encode()).hexdigest()
        if id not in groups:
            groups[id] = {'id':id,'description':facts.description,'institution':facts.institution,
                          'connection_id':facts.key[0],'product':facts.product,'direction':facts.direction,
                          'currency':facts.currency,'confidence':confidence,'reason':reason,
                          'decision':decision,'rules':related,'rows':[],'statuses':Counter(),'amount':Decimal(0),
                          'evidence':{'origin':reason,'similar_confirmed':0,
                                      'conflict':reason.endswith('CONFLICT'),
                                      'provider_merchant':reason.startswith('PROVIDER_')},
                          'start':facts.date,'end':facts.date}
        group = groups[id]
        group['rows'].append(movement)
        group['evidence']['similar_confirmed'] = max(group['evidence']['similar_confirmed'],similar)
        group['statuses'][facts.status]+=1
        group['amount']+=abs(facts.amount)
        group['start'] = min(group['start'],facts.date)
        group['end'] = max(group['end'],facts.date)
    return groups,counts,rules


def _page(body):
    offset,limit = body.get('offset',0),body.get('limit',20)
    if type(offset) is not int or not 0<=offset<=MAX_MATCHES or type(limit) is not int or not 1<=limit<=PAGE_LIMIT:
        invalid()
    return offset,limit


def _details(movement):
    facts = movement.facts
    return {'identity':dict(zip(IDENTITY,facts.key)), 'description':facts.description,
            'previous':classification_contract(movement.decision,facts)}


def _group_data(group):
    return {**{key:value for key,value in group.items() if key not in ('rows','amount')},
            'count':len(group['rows']),'amount':format(group['amount'],'f'),
            'accounts':len({row.facts.key[1] for row in group['rows']})}


def read(db,settings,action,body):
    _required(body,(),('scope','group','offset','limit','order','confidence','nature'))
    scope = _scope(body.get('scope',{}))
    offset,limit = _page(body)
    order = body.get('order','count')
    confidence,nature = body.get('confidence'),body.get('nature')
    if (order not in ('count','amount','confidence') or confidence is not None and confidence not in CONFIDENCE
        or nature is not None and (not isinstance(nature,str) or nature not in NATURES)):
        invalid()
    with localcontext() as context:
        context.prec = 90
        groups,counts,rules = _scan(db,settings,scope)
    if action=='bulk_coverage':
        ordered = sorted(rules.values(),key=lambda rule:(-rule['count'],rule['id']))
        return {'counts':counts,'total':len(ordered),'items':[
            {**rule,'amounts':{ccy:format(value,'f') for ccy,value in sorted(rule['amounts'].items())}}
            for rule in ordered[offset:offset+limit]],'offset':offset}
    if 'group' in body:
        group = groups.get(string(body['group'],64))
        if not group:
            raise SyncError('RESOURCE_NOT_FOUND',404)
        return {'counts':counts,'group':_group_data(group),'offset':offset,
                'items':[_details(row) for row in group['rows'][offset:offset+limit]]}
    ordered = sorted((g for g in groups.values() if (not confidence or g['confidence']==confidence)
                      and (not nature or (g['decision'] or {}).get('nature')==nature)),key={
        'count':lambda g:(-len(g['rows']),g['id']),
        'amount':lambda g:(g['currency'],-g['amount'],g['id']),
        'confidence':lambda g:(CONFIDENCE.index(g['confidence']),-len(g['rows']),g['id']),
    }[order])
    return {'counts':counts,'total':len(ordered),'items':[_group_data(g) for g in ordered[offset:offset+limit]],
            'offset':offset,'amount_order':'WITHIN_CURRENCY' if order=='amount' else None}


def purpose_review(db,settings,body):
    _required(body,(),('scope','offset','limit','resolution'))
    offset,limit = _page(body)
    scope = _scope(body.get('scope',{}))
    resolution = body.get('resolution')
    if resolution not in (None,'PROVISIONAL','PROBABLE','LEGACY_GENERIC'):
        invalid()
    _,movements = _movements(db,settings,scope)
    results = []
    for movement in movements:
        facts = movement.facts
        if not _in_scope(movement,scope):
            continue
        decision = classification_contract(movement.decision,facts)
        purpose = decision['purpose_resolution']
        if purpose in ('PROVISIONAL','PROBABLE','LEGACY_GENERIC') and (not resolution or resolution==purpose):
            results.append((facts.currency or '',-abs(facts.amount or Decimal(0)),facts.key,movement))
    results.sort()
    return {'total':len(results),'offset':offset,'next_offset':offset+limit if offset+limit<len(results) else None,
            'items':[_details(item[3]) for item in results[offset:offset+limit]]}


def _plan(db,settings,request):
    _required(request,('groups',),('scope','exclude','confidence','category','nature','max_items','materiality'))
    scope = _scope(request.get('scope',{}))
    limits = None
    if 'materiality' in request:
        budget = request['materiality']
        _required(budget,('movement_max','group_max','total_max'))
        limits = tuple(money(budget[name]) for name in ('movement_max','group_max','total_max'))
        if (any(value is None or value<=0 for value in limits) or not limits[0]<=limits[1]<=limits[2]
            or scope.get('direction')!='outgoing' or not scope.get('currency')):
            invalid('CLASSIFICATION_MATERIALITY_SCOPE')
    entries,excluded = request['groups'],request.get('exclude',[])
    limit = request.get('max_items',DEFAULT_LIMIT)
    if (not isinstance(entries,list) or len(entries)>MAX_LIMIT or not isinstance(excluded,list)
        or len(excluded)>MAX_LIMIT or type(limit) is not int or not 1<=limit<=MAX_LIMIT):
        invalid()
    counts_by = {key:Counter() for key in ('category','nature','institution','product','status')}
    excludes = {_identity(item) for item in excluded}
    if len(excludes)!=len(excluded):
        invalid()
    overrides = {}
    for entry in entries:
        _required(entry,('id',),('decision',))
        key = string(entry['id'],64)
        if key in overrides:
            invalid()
        overrides[key] = entry.get('decision')
    confidence = request.get('confidence','HIGH')
    category,nature = request.get('category'),request.get('nature')
    if (confidence not in (*CONFIDENCE,'ALL') or ('category' in request and not string(category,120))
        or 'nature' in request and (not isinstance(nature,str) or nature not in NATURES)):
        invalid()
    groups,counts,_ = _scan(db,settings,scope)
    if overrides.keys()-groups.keys():
        raise SyncError('CLASSIFICATION_STALE',409)
    selected = sorted(overrides) if entries else sorted(
        key for key,g in groups.items() if g['decision'] and confidence in ('ALL',g['confidence'])
        and (not category or g['decision'].get('category')==category)
        and (not nature or g['decision'].get('nature')==nature))
    signature = sha256(encode(request).encode())
    plan,impact,results,sample = [],[],[],[]
    dates = []
    reasons = Counter()
    approved_amounts = defaultdict(Decimal)
    for key in selected:
        group = groups[key]
        requested = overrides.get(key)
        proposal = requested if requested is not None else group['decision']
        if not proposal:
            raise SyncError('CLASSIFICATION_DECISION_REQUIRED',422)
        if group['decision'] is None and not (
            isinstance(proposal,dict) and 'nature' in proposal and proposal['nature']!='UNKNOWN'
            and ('category' in proposal or 'category_id' in proposal)
        ):
            raise SyncError('CLASSIFICATION_DECISION_REQUIRED',422)
        # A category correction retains the suggested financial nature and provenance fields.
        base = group['decision'] or group['rows'][0].decision
        after = _manual_result(db,base,proposal,True)
        if after['nature']=='UNKNOWN':
            raise SyncError('CLASSIFICATION_DECISION_REQUIRED',422)
        result = {'id':key,'proposed':after,'confidence':group['confidence'],'rules':group['rules'],'reason':group['reason'],
                  'applied':0,'excluded':0}
        if limits:
            candidates = [movement for movement in group['rows'] if movement.facts.key not in excludes
                          and movement.facts.status=='POSTED' and abs(movement.facts.amount)<=limits[0]
                          and (movement.facts.product=='CREDIT' or not GENERIC.match(movement.merchant))
                          and movement.decision.get('nature') not in ('OWN_TRANSFER','CARD_PAYMENT','SALARY','APPLICATION','REDEMPTION')]
            amount = sum((abs(movement.facts.amount) for movement in candidates),Decimal(0))
            if after['nature']!='EXPENSE' or amount>limits[1] or approved_amounts[scope['currency']]+amount>limits[2]:
                candidates = []
            eligible_keys = {movement.facts.key for movement in candidates}
            after['purpose_resolution'] = 'PROVISIONAL'
        for movement in group['rows']:
            facts,before = movement.facts,movement.decision
            if facts.key in excludes or facts.status!='POSTED':
                reasons['EXPLICIT_EXCLUSION' if facts.key in excludes else 'BANK_PENDING']+=1
                result['excluded']+=1
                continue
            if limits and facts.key not in eligible_keys:
                reasons['MATERIALITY_OR_PROTECTED']+=1
                result['excluded']+=1
                continue
            if len(plan)>=limit:
                raise SyncError('CLASSIFICATION_LIMIT',409)
            signature.update(encode([key,facts.key,movement.fingerprint,before,after]).encode())
            plan.append((facts.key,before.get('event'),movement.previous_json,encode(before),encode(after)))
            dates.append(facts.date)
            result['applied']+=1
            approved_amounts[facts.currency]+=abs(facts.amount)
            values = (after['category'],after['nature'],facts.institution,facts.product,facts.status)
            for dimension,value in zip(counts_by,values):
                counts_by[dimension][value]+=1
            impact.append((facts,before,after,'apply'))
            if len(sample)<10:
                sample.append({**_details(movement),'proposed':classification_contract(after,facts)})
        results.append(result)
    if not plan:
        raise SyncError('CLASSIFICATION_EMPTY_SELECTION',422)
    direct = {'digest':signature.hexdigest(),'scan':counts,'eligible':len(plan),'counts':counts_by,
              'start':min(dates),'end':max(dates),'impact':_impact(impact),'exclusions':reasons,
              'amounts':{currency:format(amount,'f') for currency,amount in sorted(approved_amounts.items())},
              'group_count':len(results),'groups':results[:PAGE_LIMIT],'sample':sample}
    if limits:
        direct['materiality'] = {'currency':scope['currency'],**request['materiality']}
    return direct,plan,results


def preview(admin,db,request,deadline,*,token_only=False,category_only=False):
    from .open_finance_adjusted import financial_preview
    with localcontext() as context:
        context.prec = 90
        planner = _category_plan if category_only else _plan
        direct,plan,groups = planner(db,admin.service.settings,request)
    scope = {'start':direct['start'],'end':direct['end'],'currency':'ALL','history':False}
    adjusted = financial_preview(db,admin.service.settings,admin.service.clock.today(),scope,plan,
                                 deadline=deadline,token_only=token_only,include_affected_dates=True)
    return {**direct,'adjusted':adjusted,'financial_digest':admin._financial_digest(direct['digest'],adjusted)},plan,groups


def _category_plan(db,settings,request):
    _required(request,('patches',))
    patches = request['patches']
    if not isinstance(patches,list) or not 1<=len(patches)<=MAX_LIMIT:
        invalid('CLASSIFICATION_LIMIT')
    entries = {}
    for patch in patches:
        _required(patch,('identity','event','category_id'),('subcategory_id',))
        key = _identity(patch['identity'])
        if key in entries or any(type(value) is not int or not 0<value<2**63 for value in
                (patch['category_id'],*(patch[key] for key in ('event','subcategory_id') if patch.get(key) is not None))):
            invalid()
        entries[key] = patch
    _, movements = _movements(db,settings,{},identities=entries)
    if len(movements)!=len(entries):
        raise SyncError('CLASSIFICATION_STALE',409)
    category_ids = encode(sorted({entry['category_id'] for entry in entries.values()}))
    categories = dict(db.execute("SELECT id,name FROM categories WHERE active=1 AND id IN (SELECT value FROM json_each(?))",
                                 (category_ids,)).fetchall())
    children = {(row['category_id'],row['id']):row['name'] for row in db.execute("""SELECT id,category_id,name
        FROM of_finance_subcategories WHERE active=1 AND category_id IN (SELECT value FROM json_each(?))""",(category_ids,))}
    taxonomy = {'category','category_id','subcategory','subcategory_id'}
    signature = sha256(encode(request).encode())
    plan, rows, dates = [],[],[]
    groups = {}
    for movement in movements:
        facts,before = movement.facts,movement.decision
        patch = entries[facts.key]
        event,category,child = patch['event'],patch['category_id'],patch.get('subcategory_id')
        if movement.state!='CLASSIFIED' or facts.status!='POSTED' or before.get('event')!=event:
            raise SyncError('CLASSIFICATION_STALE',409)
        if category not in categories or child is not None and (category,child) not in children:
            raise SyncError('RESOURCE_NOT_FOUND',404)
        after = {key:value for key,value in before.items() if key not in taxonomy|{'event'}}
        after.update(category=categories[category],category_id=category)
        if child is not None:
            after.update(subcategory=children[category,child],subcategory_id=child)
        if {key:before[key] for key in taxonomy if key in before}=={key:after[key] for key in taxonomy if key in after}:
            continue
        signature.update(encode([facts.key,movement.fingerprint,before,after]).encode())
        plan.append((facts.key,event,movement.previous_json,encode(before),encode(after)))
        rows.append((facts,before,after,'category_only'))
        dates.append(facts.date)
        group = groups.setdefault((category,child),{'category_id':category,'subcategory_id':child,'applied':0})
        group['applied'] += 1
    if not plan:
        raise SyncError('CLASSIFICATION_EMPTY_SELECTION',422)
    grouped = list(groups.values())
    return {'digest':signature.hexdigest(),'mode':'CATEGORY_ONLY','eligible':len(plan),'fields':sorted(taxonomy),
            'start':min(dates),'end':max(dates),'impact':_impact(rows),
            'group_count':len(groups),'groups':grouped[:PAGE_LIMIT]},plan,grouped


def _replay(db,body,actor,digest,financial):
    existing = db.execute('SELECT * FROM of_classification_manual_batches WHERE preview_digest=?',(digest,)).fetchone()
    if existing:
        recorded = json.loads(existing['request_json'])
        if existing['actor']!=actor or recorded.get('bulk')!=body['request'] or recorded.get('financial_digest')!=financial:
            raise SyncError('CLASSIFICATION_STALE',409)
        return {'id':existing['id'],'applied':existing['applied_count'],'replayed':True}


def apply(admin,db,body,actor,*,category_only=False):
    _required(body,('request','digest','financial_digest','confirmed'))
    if body['confirmed'] is not True:
        invalid('CLASSIFICATION_CONFIRMATION_REQUIRED')
    if not isinstance(body['request'],dict) or category_only != ('patches' in body['request']):
        invalid()
    digest = string(body['digest'],64)
    financial = string(body['financial_digest'],64)
    request_fields = {'bulk':body['request'],'financial_digest':financial}
    version = db.execute('PRAGMA data_version').fetchone()[0]
    with read_view(db,seconds=PROJECTION_SECONDS) as deadline:
        existing = _replay(db,body,actor,digest,financial)
        if existing:
            return existing
        try:
            direct,plan,groups = preview(admin,db,body['request'],deadline,token_only=True,category_only=category_only)
        except SyncError as error:
            if error.code in ('CLASSIFICATION_EMPTY_SELECTION','CLASSIFICATION_LIMIT','RESOURCE_NOT_FOUND'):
                raise SyncError('CLASSIFICATION_STALE',409) from error
            raise
        if direct['digest']!=digest or direct['financial_digest']!=financial:
            raise SyncError('CLASSIFICATION_STALE',409)
    db.execute('PRAGMA query_only=OFF')
    with admin.service._write(db):
        existing = _replay(db,body,actor,digest,financial)
        if existing:
            return existing
        # Same SQLite connection, with the write reservation acquired. A peer
        # may have committed between ending our read and acquiring the lock.
        if db.execute('PRAGMA data_version').fetchone()[0]!=version:
            raise SyncError('CLASSIFICATION_STALE',409)
        stamp = admin.service._time()[1]
        batch = uuid4().hex
        db.execute('INSERT INTO of_classification_manual_batches VALUES (?,?,?,?,?,?)',
                   (batch,digest,encode({**request_fields,'groups':groups}),len(plan),stamp,actor))
        for key,previous,raw,before,after in plan:
            _append(db,key,'MANUAL',stamp,actor,after,previous,raw,effective=before,manual_batch=batch)
    return {'id':batch,'applied':len(plan),'replayed':False,'group_count':len(groups),'groups':groups[:PAGE_LIMIT]}


def result(db,body):
    _required(body,('id',),('offset','limit'))
    id = string(body['id'],32)
    offset,limit = _page(body)
    batch = db.execute('SELECT * FROM of_classification_manual_batches WHERE id=?',(id,)).fetchone()
    recorded = json.loads(batch['request_json']) if batch else {}
    if 'bulk' not in recorded:
        raise SyncError('RESOURCE_NOT_FOUND',404)
    rows = db.execute("""SELECT id,connection_id,account_id,transaction_id,action,decision_json,
            previous_effective_json,reverses_event,recorded_at,actor FROM of_classification_events
        WHERE manual_batch_id=? ORDER BY id LIMIT ? OFFSET ?""",(id,limit+1,offset)).fetchall()
    return {'id':id,'applied':batch['applied_count'],'recorded_at':batch['recorded_at'],'actor':batch['actor'],
            'group_count':len(recorded.get('groups',[])),'groups':recorded.get('groups',[])[offset:offset+limit],
            'next_offset':offset+limit if len(rows)>limit else None,'items':[
                {**{key:row[key] for key in ('id','action','actor','recorded_at','reverses_event')},
                 'identity':{key:row[key] for key in IDENTITY},
                 'previous':json.loads(row['previous_effective_json']) if row['previous_effective_json'] else None,
                 'decision':json.loads(row['decision_json']) if row['decision_json'] else None} for row in rows[:limit]]}
