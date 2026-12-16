"""Owner-confirmed, append-only evidence backing adjusted financial facts."""
from collections import defaultdict
from contextlib import closing
from datetime import date
from decimal import localcontext
from hashlib import sha256
import time
import json
from uuid import uuid4

from .open_finance import OpenFinanceService, SyncError
from .open_finance_adjusted_sources import PROJECTION_SECONDS, ZERO, currency_code, decimal_text, load_snapshot
from .open_finance_classification import encode, money, normalize, string
from .open_finance_query import civil, read_view

OFFICIAL = {'EXPENSE_PAYMENT','REVENUE_RECEIPT','LOCAL_CARD'}
SOURCE_TYPES = OFFICIAL | {'OF_TRANSACTION','OF_BILL','LOCAL_INVOICE','ST_ACTIVITY','EXTERNAL_STATEMENT'}
BASIS_FIELDS = ('previous_balance','refinanced_principal','new_charges','credits')
LEGACY_LINK_KINDS = {'MANUAL_IMPORT','OWN_TRANSFER','BILL_PAYMENT','BILL_BASIS'}
LINK_KINDS = LEGACY_LINK_KINDS | {'REVERSAL','SALARY_PORTABILITY','CROSS_CURRENCY_TRANSFER','EXTERNAL_BALANCE_TRANSFER'}


def invalid(code='PROJECTION_INVALID', status=422):
    raise SyncError(code,status)


def fields(body,required,optional=()):
    if not isinstance(body,dict) or not set(required)<=body.keys() or body.keys()-set(required)-set(optional):
        invalid()


def reference(raw):
    if not isinstance(raw,list) or not raw or not isinstance(raw[0],str) or raw[0] not in SOURCE_TYPES:
        invalid()
    kind = raw[0]
    if len(raw)!=(4 if kind.startswith('OF_') else 3 if kind in ('ST_ACTIVITY','EXTERNAL_STATEMENT') else 2):
        invalid()
    ref = tuple(string(value,200) for value in raw)
    if len(ref)==2 and (not ref[1].isascii() or not ref[1].isdecimal() or len(ref[1])>19 or not 0<int(ref[1])<2**63 or str(int(ref[1]))!=ref[1]):
        invalid()
    return ref


def amount_text(raw, *, zero=False):
    if not isinstance(raw,str):
        invalid()
    amount = money(raw)
    if amount is None or amount<ZERO or not zero and amount==ZERO:
        invalid()
    return decimal_text(amount.normalize()) if amount else '0'


def definition(body):
    fx_fields = ('destination_amount','destination_currency','owner_attested','intermediary')
    fields(body,('kind','left','currency','evidence'),
           ('right','amount','components','card_credit','identified_fees','identified_taxes','external_card','manual_evidence',*fx_fields))
    kind = body['kind']
    if not isinstance(kind,str) or kind not in LINK_KINDS or not currency_code(body['currency']):
        invalid()
    left = reference(body['left'])
    result = {'kind':kind,'left':list(left),'currency':body['currency'],'evidence':string(body['evidence'],500).strip()}
    if 'manual_evidence' in body:
        proof = body['manual_evidence']
        fields(proof, ('recorded_amount', 'statement_reference', 'account_verified'))
        if kind != 'MANUAL_IMPORT' or proof['account_verified'] is not True or not result['evidence']:
            invalid('MANUAL_EVENT_EVIDENCE_REQUIRED')
        result['manual_evidence'] = {
            'recorded_amount': amount_text(proof['recorded_amount']),
            'statement_reference': string(proof['statement_reference'], 120).strip(),
            'account_verified': True,
        }
        if not result['manual_evidence']['statement_reference']:
            invalid('MANUAL_EVENT_EVIDENCE_REQUIRED')
    if 'external_card' in body:
        external = body['external_card']
        if (kind!='BILL_PAYMENT' or 'card_credit' in body or 'components' in body
            or left[0]!='OF_TRANSACTION' or not isinstance(external,dict)
            or external.keys()-{'label','due_date','date_basis'}):
            invalid('EXTERNAL_CARD_PARAMETERS_INVALID')
        if body.get('owner_attested') is not True:
            invalid('EXTERNAL_CARD_OWNER_ATTESTATION_REQUIRED')
        if 'right' not in body:
            invalid('EXTERNAL_CARD_STATEMENT_REFERENCE_REQUIRED')
        if 'amount' not in body:
            invalid('EXTERNAL_CARD_PAYMENT_AMOUNT_REQUIRED')
        if external.get('date_basis','STATEMENT')!='STATEMENT':
            invalid('EXTERNAL_CARD_DUE_DATE_UNVERIFIED')
        day = civil(external.get('due_date'))
        if day is None or day!=external.get('due_date'):
            invalid('EXTERNAL_CARD_DUE_DATE_REQUIRED')
        try:
            label = string(external.get('label'),80).strip()
        except SyncError:
            invalid('EXTERNAL_CARD_LABEL_REQUIRED')
        result['external_card'] = {'label':label,'due_date':day}
    if kind=='CROSS_CURRENCY_TRANSFER':
        if (not all(key in body for key in fx_fields) or body['owner_attested'] is not True
            or not currency_code(body['destination_currency']) or body['destination_currency']==body['currency']):
            invalid('REMITTANCE_TERMS_REQUIRED')
        result.update(destination_amount=amount_text(body['destination_amount']),
                      destination_currency=body['destination_currency'],owner_attested=True,
                      intermediary=string(body['intermediary'],120).strip())
        for field in ('identified_fees','identified_taxes'):
            if field in body:
                charge = body[field]
                fields(charge,('amount','currency'))
                if not currency_code(charge['currency']):
                    invalid()
                result[field] = {'amount':amount_text(charge['amount']),'currency':charge['currency']}
    elif kind=='EXTERNAL_BALANCE_TRANSFER':
        if (left[0]!='OF_TRANSACTION' or body.get('owner_attested') is not True
            or 'right' in body or 'amount' not in body or 'components' in body or 'card_credit' in body
            or 'destination_currency' in body or 'destination_amount' in body
            or 'identified_fees' in body or 'identified_taxes' in body):
            invalid()
        return {**result,'amount':amount_text(body['amount']),'owner_attested':True,
                'intermediary':string(body.get('intermediary'),120).strip(),
                'external_coverage':'PARTIAL_BANK_SIDE_ONLY'}
    elif kind in ('BILL_PAYMENT','OWN_TRANSFER','SALARY_PORTABILITY') and body.get('owner_attested') is True:
        if (set(fx_fields)-{'owner_attested'})&body.keys():
            invalid()
        result['owner_attested'] = True
    elif set(fx_fields)&body.keys():
        invalid()
    if kind!='CROSS_CURRENCY_TRANSFER' and ('identified_fees' in body or 'identified_taxes' in body):
        invalid()
    if 'card_credit' in body:
        credit = reference(body['card_credit'])
        if kind!='BILL_PAYMENT' or credit[0]!='OF_TRANSACTION' or not result.get('owner_attested'):
            invalid()
        result['card_credit'] = list(credit)
    if kind=='BILL_BASIS':
        if left[0]!='OF_BILL' or 'right' in body or 'amount' in body:
            invalid()
        components = body.get('components')
        fields(components,BASIS_FIELDS)
        result['components'] = {key:amount_text(components[key],zero=True) for key in BASIS_FIELDS}
    else:
        if 'components' in body or 'right' not in body or 'amount' not in body:
            invalid()
        external = result.get('external_card')
        try:
            right = reference(body['right'])
        except SyncError:
            if external:
                invalid('EXTERNAL_CARD_STATEMENT_REFERENCE_INVALID')
            raise
        if external and (right[0] not in ('OF_BILL','EXTERNAL_STATEMENT') or not all(ref.strip() for ref in right[1:])):
            invalid('EXTERNAL_CARD_STATEMENT_REFERENCE_INVALID')
        if left==right or left[0]!='OF_TRANSACTION':
            invalid()
        if (kind=='MANUAL_IMPORT' and right[0] not in OFFICIAL
            or kind=='OWN_TRANSFER' and (right[0]!='OF_TRANSACTION' or left[1:3]==right[1:3])
            or kind in ('REVERSAL','SALARY_PORTABILITY') and right[0]!='OF_TRANSACTION'
            or kind=='CROSS_CURRENCY_TRANSFER' and right[0]!='ST_ACTIVITY'
            or kind=='BILL_PAYMENT' and right[0] not in ('OF_BILL','LOCAL_INVOICE','EXTERNAL_STATEMENT')):
            invalid()
        if right[0]=='EXTERNAL_STATEMENT' and not external:
            invalid('EXTERNAL_CARD_PARAMETERS_REQUIRED')
        if right[0]=='EXTERNAL_STATEMENT' and right[2]!='cycle-'+external['due_date']:
            invalid('EXTERNAL_CARD_STATEMENT_CYCLE_MISMATCH')
        if kind=='OWN_TRANSFER' and right<left:
            left,right = right,left
        try:
            amount = amount_text(body['amount'])
        except SyncError:
            if external:
                invalid('EXTERNAL_CARD_PAYMENT_AMOUNT_INVALID')
            raise
        result.update(left=list(left),right=list(right),amount=amount)
    return result


def verified_statement_cycle(snapshot,source,target):
    from .open_finance_instrument_evidence import candidate_binding
    association = candidate_binding(snapshot,target,source)
    if not association:
        return None
    observed,booked = snapshot.bills.get(source.bill),snapshot.bills.get(target.bill)
    if (not observed or not booked or not observed.date or not booked.date or booked.currency!=observed.currency
        or observed.date[:7]!=booked.date[:7]
        or abs((date.fromisoformat(observed.date)-date.fromisoformat(booked.date)).days)!=1):
        return None
    return {'association_id':association['association_id'],'imported_bill':list(observed.ref),'local_bill':list(booked.ref),
            'imported_due':observed.date,'local_due':booked.date}


class Allocations:
    """Track each source's capacity once, across all competing agreements."""
    def __init__(self):
        self.used = defaultdict(lambda:ZERO)
        self.kinds = {}
        self.basis = {}

    def accept(self, snapshot, item):
        kind = item['kind']
        left = tuple(item['left'])
        right = tuple(item.get('right',()))
        currency = item['currency']
        if any(snapshot.bindings.get(cid)!=expected for cid,expected in item.get('binding_hash',{}).items()):
            return 'SOURCE_BINDING_CHANGED'
        if kind=='BILL_BASIS':
            bill = snapshot.bills.get(left)
            if bill is None or bill.currency!=currency or bill.date is None or bill.total is None:
                return 'BILL_EVIDENCE_MISSING'
            if item.get('basis_total') is not None and money(item['basis_total'])!=bill.total:
                return 'BILL_TOTAL_CHANGED'
            if left in self.basis:
                return 'BILL_BASIS_ALREADY_CONFIRMED'
            c = {key:money(value) for key,value in item['components'].items()}
            eligible = bill.total-c['previous_balance']-c['refinanced_principal']
            if eligible<0 or c['new_charges']>eligible+c['credits']:
                return 'BILL_COMPONENTS_INCONSISTENT'
            self.basis[left] = item
            return None
        source = snapshot.sources.get(left)
        if kind=='BILL_PAYMENT' and 'external_card' in item:
            target = snapshot.bills.get(right)
            amount = money(item['amount'])
            if (not source or not source.valid or not source.is_bank or source.reversed_on
                or source.direction!='outgoing' or source.currency!=currency or source.nature!='CARD_PAYMENT'
                or source.classification.get('state')!='CLASSIFIED'
                or source.classification.get('participation')!='INCLUDE'):
                return 'EXTERNAL_CARD_PAYMENT_UNPROVEN'
            if target and (target.historical or target.currency!=currency
                           or target.date!=item['external_card']['due_date']):
                return 'EXTERNAL_STATEMENT_CONFLICT'
            if amount!=source.amount or self.used[left] or not self._available(left,source.amount,amount,kind):
                return 'ALLOCATION_EXCEEDS_SOURCE'
            self.used[left]+=amount
            self.used[right]+=amount
            self.kinds[left]=kind
            return None
        if kind=='EXTERNAL_BALANCE_TRANSFER':
            amount = money(item['amount'])
            if (not source or not source.valid or not source.is_bank or source.currency!=currency
                or source.nature not in ('OWN_TRANSFER','INTERNAL','UNKNOWN','REVERSAL')
                or source.amount!=amount or source.reversed_on):
                return 'EXTERNAL_BALANCE_TRANSFER_UNPROVEN'
            if not self._available(left,source.amount,amount,kind):
                return 'ALLOCATION_EXCEEDS_SOURCE'
            self.used[left]+=amount
            self.kinds[left]=kind
            return None
        if kind=='CROSS_CURRENCY_TRANSFER':
            target = snapshot.broker_transfers.get(right)
            amount,received = money(item['amount']),money(item['destination_amount'])
            if (not source or not target or not source.valid or source.reversed_on or not source.is_bank
                or source.direction!='outgoing' or source.nature not in ('OWN_TRANSFER','UNKNOWN','INTERNAL')
                or source.currency!=currency or target.currency!=item['destination_currency']
                or source.amount!=amount or target.amount!=received
                or abs((date.fromisoformat(target.date)-date.fromisoformat(source.date)).days)>7):
                return 'INVESTMENT_REMITTANCE_UNPROVEN'
            if not self._available(left,source.amount,amount,kind) or not self._available(right,target.amount,received,kind):
                return 'ALLOCATION_EXCEEDS_SOURCE'
            self.used[left]+=amount
            self.used[right]+=received
            self.kinds[left]=self.kinds[right]=kind
            return None
        target = snapshot.bills.get(right) if kind=='BILL_PAYMENT' else snapshot.sources.get(right)
        if source is None or target is None or not source.valid or source.reversed_on:
            return 'SOURCE_UNAVAILABLE'
        if source.currency!=currency or target.currency!=currency:
            return 'CURRENCY_MISMATCH'
        amount = money(item['amount'])
        if amount is None or not self._available(left,source.amount,amount,kind):
            return 'ALLOCATION_EXCEEDS_SOURCE'
        right_amount = amount
        proof = item.get('manual_evidence')
        if proof and kind == 'MANUAL_IMPORT':
            right_amount = money(proof['recorded_amount'])
            if (right_amount != target.amount or amount != source.amount or self.used[left] or self.used[right]
                or not target.valid or target.reversed_on or target.date > snapshot.today or source.date > snapshot.today
                or source.classification.get('included') is False or
                source.nature not in ('EXPENSE', 'INCOME', 'SALARY', 'INVESTMENT_INCOME', 'UNKNOWN', 'CHARGE', 'TAX')):
                return 'MANUAL_EVENT_EVIDENCE_CHANGED'
            source_day = source.original_date if source.card else source.date
            target_day = target.original_date if target.card else target.date
            if (not source_day or not target_day
                or abs((date.fromisoformat(source_day) - date.fromisoformat(target_day)).days) > 7):
                return 'MANUAL_EVENT_DATE_MISMATCH'
            if source.card:
                observed = snapshot.bills.get(source.bill)
                booked = snapshot.bills.get(target.bill)
                if not observed or not booked or not observed.date or not booked.date or booked.currency != currency:
                    return 'MANUAL_CARD_STATEMENT_MISMATCH'
                if observed.date!=booked.date:
                    recorded = item.get('statement_cycle_evidence')
                    recorded_matches = (recorded and recorded['imported_bill']==list(observed.ref)
                                        and recorded['local_bill']==list(booked.ref)
                                        and recorded['imported_due']==observed.date and recorded['local_due']==booked.date)
                    if not recorded_matches and not verified_statement_cycle(snapshot,source,target):
                        return 'MANUAL_CARD_STATEMENT_MISMATCH'
                if (source.installment and target.installment
                    and source.installment[0] != target.installment[-1]):
                    return 'MANUAL_CARD_INSTALLMENT_MISMATCH'
        if kind=='BILL_PAYMENT':
            if not source.is_bank or source.direction!='outgoing' or source.nature not in ('CARD_PAYMENT','UNKNOWN','SETTLEMENT'):
                return 'PAYMENT_SOURCE_INCOMPATIBLE'
            if target.date is None or target.total is not None and self.used[right]+amount>target.total:
                return 'PAYMENT_EXCEEDS_BILL'
        else:
            if not target.valid or target.reversed_on:
                return 'SOURCE_UNAVAILABLE'
            if not self._available(right,target.amount,right_amount,kind):
                return 'ALLOCATION_EXCEEDS_SOURCE'
            if kind=='OWN_TRANSFER':
                if not source.is_bank or not target.is_bank or source.direction==target.direction:
                    return 'TRANSFER_DIRECTION_INCOMPATIBLE'
                if source.amount!=amount or target.amount!=amount:
                    return 'TRANSFER_REQUIRES_FULL_ALLOCATION'
            elif kind=='SALARY_PORTABILITY':
                if (not source.is_bank or not target.is_bank or left[1:3]==right[1:3] or
                    source.direction!='incoming' or target.direction!='incoming' or
                    source.nature!='SALARY' or target.nature!='SALARY' or
                    'portabilidade' not in normalize(target.description or '').split() or
                    'portabilidade' in normalize(source.description or '').split() or
                    not 0<=(date.fromisoformat(target.date)-date.fromisoformat(source.date)).days<=7):
                    return 'SALARY_PORTABILITY_UNPROVEN'
                if (source.amount!=amount or target.amount!=amount or
                    any(row.classification.get('state')!='CLASSIFIED' or row.classification.get('included') is False
                        for row in (source,target))):
                    return 'SALARY_PORTABILITY_UNPROVEN'
            elif kind=='REVERSAL':
                if (left[1:3]!=right[1:3] or source.direction!='incoming' or target.direction!='outgoing'
                    or source.nature not in ('REVERSAL','UNKNOWN') or target.nature not in ('EXPENSE','CHARGE','TAX')
                    or source.date<target.date or target.classification.get('state')!='CLASSIFIED'
                    or target.classification.get('included') is False or source.classification.get('included') is False):
                    return 'REVERSAL_COUNTERPART_UNPROVEN'
                bill = snapshot.bills.get(target.bill) if target.card else None
                if target.card and (not bill or not bill.date or bill.currency!=currency):
                    return 'CARD_BILL_DATE_OR_CURRENCY_UNPROVEN'
            elif (source.direction!=target.direction or bool(source.card)!=bool(target.card)
                  or source.card and (source.bill is None or source.bill not in snapshot.bills
                                     or snapshot.bills[source.bill].date is None
                                     or snapshot.bills[source.bill].currency!=currency
                                     or source.nature not in ('EXPENSE','UNKNOWN','TAX','CHARGE'))):
                return 'MANUAL_SOURCE_INCOMPATIBLE'
        self.used[left] += amount
        self.used[right] += right_amount
        self.kinds[left] = kind
        self.kinds[right] = kind
        return None

    def _available(self, ref, capacity, amount, kind):
        return self.kinds.get(ref,kind)==kind and self.used[ref]+amount<=capacity


def accepted_links(snapshot):
    books = Allocations()
    active,stale = [],[]
    for row in snapshot.links:
        item = {**row['definition'],'link_id':row['link_id'],'revision':row['revision']}
        reason = books.accept(snapshot,item)
        if reason:
            stale.append({'link_id':row['link_id'],'kind':row['kind'],'reason':reason,
                          'sources':[obj for obj in (item['left'],item.get('right')) if obj]})
        else:
            active.append(item)
    return books,active,stale


def _evidence_key(snapshot, ref):
    source = snapshot.sources.get(ref) or snapshot.broker_transfers.get(ref)
    if source:
        return [source.fingerprint,decimal_text(source.amount),source.currency,source.direction,source.date,
                source.status,source.reversed_on,source.bill,source.classification]
    bill = snapshot.bills.get(ref)
    return [bill.fingerprint,bill.date,decimal_text(bill.total),bill.currency] if bill else None


def snapshot_token(snapshot, refs=None):
    """Fingerprint the evidence, including changes made by a concurrent reclassification."""
    keys = sorted(refs if refs is not None else snapshot.sources.keys() | snapshot.bills.keys() | snapshot.broker_transfers.keys())
    digest = sha256(encode([snapshot.today,snapshot.coverage,snapshot.bindings,snapshot.link_revision]).encode())
    for key in keys:
        digest.update(encode([key,_evidence_key(snapshot,key)]).encode())
    if snapshot.instrument_associations:
        digest.update(encode(list(snapshot.instrument_associations.values())).encode())
    for row in snapshot.links:
        item = row['definition']
        if refs is None or any(tuple(item.get(side,())) in refs for side in ('left','right')):
            digest.update(encode([row['link_id'],row['revision'],item]).encode())
    return digest.hexdigest()


def manual_audit_reason(snapshot, item, books):
    if item['kind']!='MANUAL_IMPORT' or not item['evidence'].startswith('OPERATIONAL:CONSISTENCY_AUDIT:'):
        return None
    from .open_finance_adjusted_facts import _group
    from .open_finance_instrument_evidence import candidate_binding
    from .open_finance_reconciliation_audit import terms
    left, right = tuple(item['left']), tuple(item['right'])
    source, target = snapshot.sources.get(left), snapshot.sources.get(right)
    if source is None or target is None or _group(source)!='pending_outgoing':
        return None
    if (source.nature not in ('EXPENSE','UNKNOWN','CHARGE','TAX') or source.date!=target.date
        or source.amount!=target.amount or source.amount!=money(item['amount'])
        or target.nature!='EXPENSE' or source.date>snapshot.today
        or source.classification.get('included') is False or books.used[left] or books.used[right]
        or not (terms(source.description) & terms(target.description))
        or not candidate_binding(snapshot,target,source)):
        return 'PENDING_OUTGOING_EVIDENCE_UNPROVEN'
    return None


def _preview(snapshot, item):
    books,_,_ = accepted_links(snapshot)
    item = dict(item)
    if item['kind']=='BILL_BASIS':
        bill = snapshot.bills.get(tuple(item['left']))
        if bill and bill.total is not None:
            item['basis_total'] = decimal_text(bill.total)
    refs = {tuple(item[side]) for side in ('left','right') if side in item}
    item['binding_hash'] = {ref[1]:snapshot.bindings.get(ref[1]) for ref in refs if ref[0].startswith('OF_')}
    reason = manual_audit_reason(snapshot,item,books) or books.accept(snapshot,item)
    evidence = item['evidence'].split(':',2)
    operational = len(evidence)==3 and evidence[0]=='OPERATIONAL'
    token = snapshot_token(snapshot,None if operational else refs)
    if operational and evidence[2]!=token:
        reason = 'PROJECTION_STALE'
    digest = sha256(encode([item,token]).encode()).hexdigest()
    return {'contract':'FINANCE-RECONCILIATION/1','digest':digest,'valid':reason is None,'reason':reason,
            'proposal':{key:value for key,value in item.items() if key not in ('binding_hash','basis_total')},
            'bill_total_observed':item.get('basis_total'),'sources':[{'reference':list(ref),'available':_evidence_key(snapshot,ref) is not None}
                                       for ref in sorted(refs)]}


def append_link(db, item, link_id, digest, actor, stamp):
    db.execute("""INSERT INTO finance_projection_link_events
                 (link_id,revision,state,kind,left_ref,right_ref,definition,confirmation_digest,recorded_at,actor)
                 VALUES (?,1,'CONFIRMED',?,?,?,?,?,?,?)""",
               (link_id,item['kind'],encode(item['left']),encode(item['right']) if 'right' in item else None,
                encode(item),digest,stamp,actor))


def _candidates(snapshot, body):
    fields(body,('source',))
    ref = reference(body['source'])
    source = snapshot.sources.get(ref)
    if not source or not source.valid or ref[0]!='OF_TRANSACTION':
        invalid('RESOURCE_NOT_FOUND',404)
    candidates = []
    for other in snapshot.sources.values():
        if (other.ref[0] not in OFFICIAL or not other.valid or other.reversed_on or other.currency!=source.currency
            or other.direction!=source.direction or bool(other.card)!=bool(source.card)):
            continue
        comparable = other.original_date or other.date
        origin = source.original_date or source.date
        days = abs((date.fromisoformat(comparable)-date.fromisoformat(origin)).days)
        if days<=7:
            candidates.append((abs(other.amount-source.amount),days,other.ref,other))
    return {'contract':'FINANCE-RECONCILIATION/1','confirmed':False,'count':len(candidates),
            'items':[{'reference':list(other.ref),'category':other.category,'date':other.date,
                      'purchase_date':other.original_date,'appropriation_date':other.date,
                      'amount':decimal_text(other.amount),'currency':other.currency,'distance_days':days}
                     for _,days,_,other in sorted(candidates)[:50]]}


def _history(db,query):
    if set(query)-{'before'}:
        invalid()
    before=query.get('before',['9223372036854775807'])[0]
    if not before.isascii() or not before.isdecimal() or len(before)>19 or not 0<int(before)<=2**63-1:
        invalid()
    rows = db.execute("""SELECT rowid,link_id,revision,state,kind,definition,recorded_at,actor
                        FROM finance_projection_link_events WHERE rowid<? ORDER BY rowid DESC LIMIT 51""",(int(before),)).fetchall()
    return {'contract':'FINANCE-RECONCILIATION/1',
            'items':[{**dict(row),'definition':json.loads(row['definition'])} for row in rows[:50]],
            'before':rows[49]['rowid'] if len(rows)>50 else None}


def _commit(db, snapshot, body, who, stamp, *, scoped_replay=False):
    fields(body,('proposal','digest','confirmed'))
    if body['confirmed'] is not True:
        invalid('PROJECTION_CONFIRMATION_REQUIRED')
    digest = string(body['digest'],64)
    item = definition(body['proposal'])
    existing = db.execute('SELECT link_id,definition,actor FROM finance_projection_link_events WHERE confirmation_digest=?',(digest,)).fetchone()
    if existing:
        stored = json.loads(existing['definition'])
        stored.pop('basis_total',None)
        stored.pop('binding_hash',None)
        if stored!=item or scoped_replay and existing['actor']!=who:
            invalid('PROJECTION_STALE',409)
        state = db.execute("SELECT revision,state FROM finance_projection_link_events WHERE link_id=? ORDER BY revision DESC LIMIT 1",
                           (existing['link_id'],)).fetchone()
        return {'id':existing['link_id'],**dict(state),'replayed':True}
    outcome = _preview(snapshot,item)
    if outcome['digest']!=digest:
        invalid('PROJECTION_STALE',409)
    if not outcome['valid']:
        invalid(outcome['reason'],409)
    refs = (tuple(item[side]) for side in ('left','right') if side in item)
    item['binding_hash'] = {ref[1]:snapshot.bindings.get(ref[1]) for ref in refs if ref[0].startswith('OF_')}
    if item['kind']=='BILL_BASIS':
        item['basis_total'] = outcome['bill_total_observed']
    link_id = uuid4().hex
    append_link(db,item,link_id,digest,who,stamp)
    return {'id':link_id,'revision':1,'state':'CONFIRMED','replayed':False}


def _reverse(db,body,who,stamp,*,scoped_replay=False):
    fields(body,('id','revision','confirmed','reason'))
    if body['confirmed'] is not True:
        invalid('PROJECTION_CONFIRMATION_REQUIRED')
    link_id = string(body['id'],32)
    reason = string(body['reason'],500).strip()
    if type(body['revision']) is not int or body['revision']!=1:
        invalid('PROJECTION_STALE',409)
    current = db.execute("SELECT * FROM finance_projection_link_events WHERE link_id=? ORDER BY revision DESC LIMIT 1",
                         (link_id,)).fetchone()
    if current is None:
        invalid('RESOURCE_NOT_FOUND',404)
    if current['revision']==2:
        if json.loads(current['definition']).get('reversal_reason')!=reason or scoped_replay and current['actor']!=who:
            invalid('PROJECTION_STALE',409)
        return {'id':link_id,'revision':2,'state':'REVERSED','replayed':True}
    item = {**json.loads(current['definition']),'reversal_reason':reason}
    db.execute("""INSERT INTO finance_projection_link_events
                 (link_id,revision,state,previous_revision,kind,left_ref,right_ref,definition,recorded_at,actor)
                 VALUES (?,2,'REVERSED',1,?,?,?,?,?,?)""",
               (link_id,current['kind'],current['left_ref'],current['right_ref'],encode(item),stamp,who))
    return {'id':link_id,'revision':2,'state':'REVERSED','replayed':False}


def dispatch(app,op,identity,body,query):
    if not identity.csrf:
        invalid('FORBIDDEN',403)
    return execute(app, op, identity.client_id, body, query)


def execute(app, op, actor, body, query, *, scoped_replay=False):
    if op not in {'reconciliation_links','reconciliation_candidates','reconciliation_suggestions','reconciliation_preview',
                  'reconciliation_confirm','reconciliation_reverse'}:
        invalid('NOT_FOUND',404)
    if op!='reconciliation_links' and query:
        invalid()
    if op in ('reconciliation_preview','reconciliation_confirm'):
        item = body.get('proposal',{}) if op=='reconciliation_confirm' else body
        remittance_preview = op=='reconciliation_preview' and isinstance(item,dict) and item.get('kind')=='CROSS_CURRENCY_TRANSFER'
        if isinstance(item,dict) and 'manual_evidence' in item:
            invalid('EVIDENCE_BATCH_REQUIRED')
        if isinstance(item,dict) and ('external_card' in item or
           isinstance(item.get('kind'),str) and item['kind'] in LINK_KINDS-LEGACY_LINK_KINDS and not remittance_preview):
            invalid()
    service = OpenFinanceService(app.settings,app.clock)
    today = service.clock.today()
    with closing(app.db()) as db, localcontext() as context:
        context.prec = 96
        if op in ('reconciliation_confirm','reconciliation_reverse'):
            with service._write(db):
                _,stamp = service._time()
                if op=='reconciliation_reverse':
                    link_id = body.get('id')
                    if isinstance(link_id,str):
                        row = db.execute('SELECT kind,left_ref FROM finance_projection_current_links WHERE link_id=?',
                                         (link_id,)).fetchone()
                        if row and (row['kind']=='REVERSAL' or row['kind']=='BILL_BASIS' and db.execute(
                            "SELECT 1 FROM finance_projection_current_links WHERE kind='BILL_PAYMENT' AND right_ref=?",
                            (row['left_ref'],)).fetchone()):
                            invalid('BULK_REVERSAL_REQUIRED',409)
                    return _reverse(db,body,actor,stamp,scoped_replay=scoped_replay),200
                snapshot = load_snapshot(db,app.settings,today,time.monotonic()+PROJECTION_SECONDS)
                return _commit(db,snapshot,body,actor,stamp,scoped_replay=scoped_replay),200
        with read_view(db,seconds=PROJECTION_SECONDS) as deadline:
            if op=='reconciliation_links':
                fields(body,())
                return _history(db,query),200
            proposal = definition(body) if op=='reconciliation_preview' else None
            broker_refs = (tuple(proposal['right']),) if proposal and proposal['kind']=='CROSS_CURRENCY_TRANSFER' else ()
            snapshot = load_snapshot(db,app.settings,today,deadline,broker_refs=broker_refs)
            if op=='reconciliation_suggestions':
                from .open_finance_operational_reconciliation import suggestions
                return suggestions(snapshot,body),200
            if op=='reconciliation_candidates':
                return _candidates(snapshot,body),200
            outcome = _preview(snapshot,proposal)
            if broker_refs:
                outcome['confirmation_channel'] = 'BULK_RECONCILIATION'
                if outcome['valid']:
                    target = snapshot.broker_transfers[broker_refs[0]]
                    outcome['currency_legs'] = [
                        {'currency':proposal['currency'],'amount':proposal['amount'],'direction':'outgoing'},
                        {'currency':target.currency,'amount':decimal_text(target.amount),'direction':'incoming'},
                    ]
                    outcome['effective_source_per_destination'] = decimal_text(money(proposal['amount'])/target.amount)
            return outcome,200
