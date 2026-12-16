"""Preview and confirm a selected set of links in one financial snapshot."""
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import replace
from datetime import date
from decimal import localcontext
from hashlib import sha256
import re
from uuid import uuid4

from . import finance_batch_audit as audit
from .open_finance import OpenFinanceService, SyncError
from .open_finance_adjusted import Filters, report
from .open_finance_adjusted_facts import build
from .open_finance_adjusted_sources import PROJECTION_SECONDS, ZERO, decimal_text, load_snapshot
from .open_finance_classification import encode, money, normalize, string
from .open_finance_query import read_view
from .open_finance_reconciliation import (
    _reverse, accepted_links, append_link, definition, fields, invalid, manual_audit_reason, snapshot_token,
    verified_statement_cycle,
)

LIMIT = 2000
VERSION = 'FINANCE-BULK-RECONCILIATION/1'
OPERATIONS = ('RECONCILIATION','RECONCILIATION_UNDO')
MONEY_FIELDS = ('adjusted_incoming','adjusted_outgoing','effective_income','net_consumption','available_result',
                'pending_incoming','pending_outgoing','adjustment_incoming','adjustment_outgoing','gross_contributions')


def _proof(*parts):
    return sha256(encode(parts).encode()).hexdigest()


def _filters(raw):
    fields(raw,(),('start','end'))
    return Filters.from_query({'start':[raw.get('start','0001-01-01')],
                               'end':[raw.get('end','9999-12-31')]})


def _prospective(snapshot, proposals, ids, token):
    from .open_finance_operational_reconciliation import PAYROLL
    books,links,_ = accepted_links(snapshot)
    used_credits = {tuple(link['card_credit']) for link in links if 'card_credit' in link}
    plan,items = [],[]
    for index,raw in enumerate(proposals):
        try:
            proposal = definition(raw)
        except SyncError as error:
            reason = error.code
            if reason != 'REMITTANCE_TERMS_REQUIRED' and not reason.startswith('EXTERNAL_CARD_'):
                if not isinstance(raw,dict) or 'external_card' not in raw or reason not in (
                    'PROJECTION_INVALID','CLASSIFICATION_INVALID'
                ):
                    raise
                reason = 'EXTERNAL_CARD_PARAMETERS_INVALID'
            items.append({'position':index,'state':'REJECTED' if index in ids else 'EXCLUDED',
                          'reason':reason if index in ids else 'NOT_SELECTED'})
            continue
        item = {**proposal}
        refs = [tuple(item[field]) for field in ('left','right') if field in item]
        item['binding_hash'] = {ref[1]:snapshot.bindings.get(ref[1]) for ref in refs if ref[0].startswith('OF_')}
        if item['kind']=='BILL_BASIS' and refs[0] in snapshot.bills:
            item['basis_total'] = decimal_text(snapshot.bills[refs[0]].total)
        evidence = item['evidence'].split(':',2)
        stale = len(evidence)==3 and evidence[0]=='OPERATIONAL' and evidence[2]!=token
        protected = item['kind']=='OWN_TRANSFER' and any(
            source and (source.nature not in ('OWN_TRANSFER','UNKNOWN','INTERNAL')
                        or PAYROLL.search(normalize(source.description or '')))
            for source in (snapshot.sources.get(ref) for ref in refs))
        if item['kind']=='EXTERNAL_BALANCE_TRANSFER' and refs[0] in snapshot.sources:
            protected = bool(PAYROLL.search(normalize(snapshot.sources[refs[0]].description or '')))
        cross_bill = (item['kind']=='BILL_PAYMENT' and 'external_card' not in item
                      and refs[1][0]=='OF_BILL' and refs[0][1]!=refs[1][1])
        credit_ref = tuple(item.get('card_credit',()))
        source = snapshot.sources.get(refs[0])
        preallocation = books.used[refs[0]] if item['kind']=='BILL_PAYMENT' else ZERO
        credit = snapshot.sources.get(credit_ref)
        unproven = cross_bill and (
            not source or not source.valid or not credit or not credit.valid or credit_ref in used_credits
            or not credit.card or credit.bill!=refs[1] or credit.direction!='incoming'
            or credit.nature!='CARD_PAYMENT' or credit.classification.get('state')!='CLASSIFIED'
            or credit.currency!=source.currency or credit.amount!=source.amount
            or not any(abs((date.fromisoformat(day)-date.fromisoformat(source.date)).days)<=7
                       for day in (credit.date,credit.provider_transaction_date,credit.provider_bill_post_date) if day))
        if index not in ids:
            reason = 'NOT_SELECTED'
        elif stale or protected:
            reason = 'PROJECTION_STALE' if stale else 'PROTECTED_CLASSIFICATION'
        elif unproven:
            reason = 'CROSS_INSTITUTION_PAYMENT_UNPROVEN'
        elif item['kind'] in ('OWN_TRANSFER','SALARY_PORTABILITY') and not item.get('owner_attested'):
            reason = 'ACCOUNT_OWNER_UNPROVEN'
        else:
            reason = manual_audit_reason(snapshot,item,books) or books.accept(snapshot,item)
        if reason is None and item['kind']=='CROSS_CURRENCY_TRANSFER':
            target = snapshot.broker_transfers[refs[1]]
            amount = money(item['amount'])
            item.update(source_date=snapshot.sources[refs[0]].date,destination_date=target.date,
                        brokerage=target.institution,effective_source_per_destination=decimal_text(amount/target.amount),
                        currency_legs=[{'currency':item['currency'],'amount':item['amount'],'direction':'outgoing'},
                                       {'currency':target.currency,'amount':decimal_text(target.amount),'direction':'incoming'}])
        context = {key:item[key] for key in ('source_date','destination_date','brokerage','external_coverage',
                                            'effective_source_per_destination','currency_legs') if key in item}
        if item['kind']=='BILL_PAYMENT' and source and source.amount is not None:
            bill = snapshot.bills.get(refs[1])
            due = item.get('external_card',{}).get('due_date') or (bill.date if bill else None)
            applied = money(item['amount']) if reason is None else ZERO
            position = ('BEFORE_DUE' if source.date<due else 'ON_DUE' if source.date==due else 'AFTER_DUE'
                        ) if due and source.date else 'UNPROVEN'
            context['payment_capacity'] = {
                'currency':source.currency,'bank_amount':decimal_text(source.amount),
                'already_allocated':decimal_text(preallocation),'this_allocation':decimal_text(applied),
                'unallocated_after_selection':decimal_text(source.amount-preallocation-applied),
                'posted_date':source.date,'statement_due':due,'timing':position,
            }
        if 'manual_evidence' in item:
            recorded = money(item['manual_evidence']['recorded_amount'])
            realized = money(item['amount'])
            manual = snapshot.sources.get(refs[1])
            if reason is None and source.card:
                cycle = verified_statement_cycle(snapshot,source,manual)
                if cycle:
                    item['statement_cycle_evidence'] = cycle
                    context['statement_cycle_evidence'] = cycle
            context['manual_impact'] = {
                'recorded_amount':decimal_text(recorded), 'observed_amount':decimal_text(realized),
                'difference':decimal_text(realized-recorded), 'currency':item['currency'],
                'recorded_account':manual.account if manual else None,
                'observed_account':source.card or source.account if source else None,
                'recorded_date':manual.date if manual else None, 'observed_date':source.date if source else None,
            }
        items.append({'position':index,'proposal':proposal,'state':'ELIGIBLE' if reason is None else 'EXCLUDED'
                      if reason=='NOT_SELECTED' else 'REJECTED','reason':reason,**context})
        if reason is None:
            if cross_bill:
                used_credits.add(credit_ref)
            plan.append((index,item))
    return plan,items


def _undo(snapshot, requested, reason):
    active = {row['link_id']:row for row in snapshot.links}
    plan,items = [],[]
    seen = set()
    for index,id in enumerate(requested):
        if not isinstance(id,str) or not re.fullmatch(r'[0-9a-f]{32}',id) or id in seen:
            invalid()
        seen.add(id)
        row = active.get(id)
        items.append({'position':index,'id':id,'state':'ELIGIBLE' if row else 'REJECTED',
                      'reason':None if row else 'LINK_NOT_ACTIVE'})
        if row:
            plan.append((index,{**row['definition'],'id':id,'revision':row['revision'],'reason':reason}))
    return plan,items


def _payment_findings(before, after, protected):
    after_amount = defaultdict(lambda:ZERO)
    for fact in after[0]:
        if fact.rule=='BILL_PAYMENT_DUPLICATE' and fact.link in protected:
            after_amount[fact.link] += fact.amount
    gaps = {evidence.get('link_id'):evidence for _,reason,evidence in after[1]
            if reason=='BILL_PAYMENT_COVERAGE_GAP'}
    findings = []
    for fact in before[0]:
        if fact.rule!='BILL_PAYMENT_DUPLICATE' or fact.link not in protected:
            continue
        covered = after_amount.get(fact.link,ZERO)
        if covered < fact.amount:
            bill, = fact.related
            findings.append({'reason':'REVERSAL_REOPENS_BILL_PAYMENT','link_id':fact.link,
                             'bill':list(bill),'payment':list(fact.source.ref),'currency':fact.source.currency,
                             'suppressed_before':decimal_text(fact.amount),'suppressed_after':decimal_text(covered),
                             'payment_returning_to_pending':decimal_text(fact.amount-covered),
                             'payment_coverage_after':gaps.get(fact.link)})
    return findings


def _category_changes(snapshot, filters, before, after):
    def totals(prepared):
        amounts = defaultdict(lambda: ZERO)
        for fact in prepared[0]:
            source = fact.source
            if fact.disposition=='included' and source.date<=snapshot.today and filters.matches(source,fact.group):
                key = (source.currency,fact.group,source.category_id,source.category)
                amounts[key] += fact.amount
        return amounts

    previous, next_amounts = totals(before), totals(after)
    changes = []
    for key in sorted(previous.keys() | next_amounts.keys(), key=lambda key:(key[0],key[1],key[2] or 0,key[3] or '')):
        old, new = previous[key], next_amounts[key]
        if old!=new:
            currency,group,category_id,category = key
            changes.append({'currency':currency,'group':group,'category_id':category_id,'category':category,
                            'before':decimal_text(old),'after':decimal_text(new),'delta':decimal_text(new-old)})
    return changes


def _plan(snapshot, request, undo, *, financial=True):
    if undo:
        fields(request,('ids','reason'),('scope','detail_offset'))
        wanted = request['ids']
    else:
        fields(request,('proposals',),('scope','selection','detail_offset'))
        wanted = request['proposals']
    if not isinstance(wanted,list) or not 1<=len(wanted)<=LIMIT:
        invalid('PROJECTION_BATCH_LIMIT')
    offset = request.get('detail_offset',0)
    if type(offset) is not int or not 0<=offset<LIMIT:
        invalid()
    filters = _filters(request.get('scope',{}))
    token = snapshot_token(snapshot)
    if undo:
        plan,items = _undo(snapshot,wanted,string(request['reason'],500).strip())
        ids = {item['id'] for _,item in plan}
        after_links = [row for row in snapshot.links if row['link_id'] not in ids]
    else:
        selection = request.get('selection',list(range(len(wanted))))
        if (not isinstance(selection,list) or not 1<=len(selection)<=len(wanted)
            or any(type(i) is not int or not 0<=i<len(wanted) for i in selection) or len(set(selection))!=len(selection)):
            invalid()
        plan,items = _prospective(snapshot,wanted,set(selection),token)
        after_links = [*snapshot.links,*({'link_id':f'preview-{index}','kind':item['kind'],
                       'revision':1,'definition':item} for index,item in plan)]
    counts = Counter(row['state'] for row in items)
    digest = _proof(VERSION,'billing-coverage-v2',{k:v for k,v in request.items() if k!='detail_offset'},token,items)
    after = replace(snapshot,links=after_links)
    # The integrity check is global even if the displayed interval excludes the payment.
    reversal_bills = {source.bill for _,item in plan if item['kind']=='REVERSAL'
                      and (source:=snapshot.sources.get(tuple(item['left']))) and source.card and source.bill}
    affected_bills = reversal_bills | {tuple(item['left']) for _,item in plan if item['kind']=='BILL_BASIS'}
    explicitly_undone = {item['id'] for _,item in plan if undo and item['kind']=='BILL_PAYMENT'}
    protected = {row['link_id'] for row in snapshot.links if row['kind']=='BILL_PAYMENT'
                 and tuple(row['definition']['right']) in affected_bills and row['link_id'] not in explicitly_undone}
    before_facts,after_facts = (build(snapshot),build(after)) if financial or protected else (None,None)
    findings = _payment_findings(before_facts,after_facts,protected) if protected else []
    financial_digest = _proof(digest,filters.start,filters.end,findings) if findings else _proof(digest,filters.start,filters.end)
    detail_count = max(len(items),len(findings))
    output = {'contract':VERSION,'digest':digest,'financial_digest':financial_digest,
              'received':len(items),'counts':dict(counts),'confirmable':bool(plan) and not counts['REJECTED'] and not findings,
              'kinds':dict(Counter(item['kind'] for _,item in plan)),
              'items':items[offset:offset+50],'details_truncated':detail_count>50,
              'next_detail_offset':offset+50 if offset+50<detail_count else None}
    if findings:
        output.update(financial_findings=findings[offset:offset+50],financial_finding_count=len(findings))
    totals = defaultdict(lambda:money('0'))
    for _,item in plan:
        if 'amount' in item:
            totals[item['currency']]+=money(item['amount'])
    output['amounts'] = {k:decimal_text(v) for k,v in sorted(totals.items())}
    if financial:
        output['adjusted'] = {'before':report(snapshot,filters,include_detail=False,prepared=before_facts),
                              'after':report(after,filters,include_detail=False,prepared=after_facts)}
        if any('manual_evidence' in item or item['evidence'].startswith('OPERATIONAL:CONSISTENCY_AUDIT:')
               for _,item in plan if 'evidence' in item):
            changes = _category_changes(snapshot,filters,before_facts,after_facts)
            output['category_changes'] = changes[offset:offset+50]
            output['category_change_count'] = len(changes)
            if offset+50<len(changes):
                output.update(details_truncated=True,next_detail_offset=offset+50)
        old,new = (output['adjusted'][state]['currencies'] for state in ('before','after'))
        output['adjusted_delta'] = {
            currency:{key:decimal_text(money(new.get(currency,{}).get(key,'0'))-money(old.get(currency,{}).get(key,'0')))
                      for key in MONEY_FIELDS} for currency in sorted(old.keys()|new.keys())
        }
    snapshot.guard()
    return output,plan


def preview(app, request, undo=False):
    with closing(app.db()) as db, read_view(db,seconds=PROJECTION_SECONDS) as deadline, localcontext() as context:
        context.prec = 96
        snapshot = load_snapshot(db,app.settings,app.clock.today(),deadline,broker_refs=_broker_refs(request))
        return _plan(snapshot,request,undo)[0]


def groups(app, request):
    from .open_finance_operational_reconciliation import suggestions
    with closing(app.db()) as db, read_view(db,seconds=PROJECTION_SECONDS) as deadline, localcontext() as context:
        context.prec = 96
        return suggestions(load_snapshot(db,app.settings,app.clock.today(),deadline),request,enhanced=True)


def _broker_refs(request):
    if not isinstance(request,dict) or not isinstance(request.get('proposals'),list):
        return ()
    return {tuple(ref) for row in request['proposals'][:LIMIT]
            if isinstance(row,dict) and row.get('kind')=='CROSS_CURRENCY_TRANSFER'
            and isinstance(ref:=row.get('right'),list) and len(ref)==3 and ref[0]=='ST_ACTIVITY'
            and all(isinstance(value,str) and len(value)<=200 for value in ref)}


def confirm(app, body, actor, undo=False):
    fields(body,('request','digest','financial_digest','confirmed','idempotency_key'))
    if body['confirmed'] is not True:
        invalid('PROJECTION_CONFIRMATION_REQUIRED')
    key = audit.operation_key(body['idempotency_key'])
    operation = OPERATIONS[undo]
    service = OpenFinanceService(app.settings,app.clock)
    with closing(app.db()) as db, localcontext() as context:
        context.prec = 96
        version = db.execute('PRAGMA data_version').fetchone()[0]
        with read_view(db,seconds=PROJECTION_SECONDS) as deadline:
            prior = audit.replay(db,operation,actor,key,body)
            if prior:
                return prior
            result,plan = _plan(load_snapshot(db,app.settings,app.clock.today(),deadline,
                                             broker_refs=_broker_refs(body['request'])),body['request'],undo,
                                financial=False)
            if any(result[k]!=body[k] for k in ('digest','financial_digest')):
                invalid('PROJECTION_STALE',409)
            if not result['confirmable']:
                invalid('PROJECTION_BATCH_REJECTED',409)
        db.execute('PRAGMA query_only=OFF')
        with service._write(db):
            prior = audit.replay(db,operation,actor,key,body)
            if prior:
                return prior
            if db.execute('PRAGMA data_version').fetchone()[0]!=version:
                invalid('PROJECTION_STALE',409)
            _,stamp = service._time()
            events = []
            batch_marker = uuid4().hex
            for position,item in plan:
                if undo:
                    action = {k:item[k] for k in ('id','revision','reason')}
                    event = _reverse(db,{**action,'confirmed':True},actor,stamp,scoped_replay=True)
                else:
                    id = uuid4().hex
                    append_link(db,item,id,_proof(batch_marker,position),actor,stamp)
                    event = {'id':id,'revision':1,'state':'CONFIRMED'}
                public = {k:v for k,v in item.items() if k not in ('binding_hash',)}
                events.append((position,event['id'],event['revision'],{**event,'position':position,'link':public}))
            return audit.record(db,operation,actor,key,body,stamp,events)
